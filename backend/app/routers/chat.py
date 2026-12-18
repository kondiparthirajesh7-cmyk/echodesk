"""Core support conversation endpoints: chat (recall -> reply -> retain), feedback, time-travel."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.db import get_db
from app.dependencies import get_groq_service, get_hindsight_service
from app.repositories import fetch_customer_row, row_to_message_out
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ContradictionOut,
    FeedbackRequest,
    FeedbackResponse,
    FrustrationSnapshotOut,
    TimeTravelResponse,
)
from app.services.groq_service import GroqNotConfiguredError, GroqService
from app.services.hindsight_service import HindsightService

router = APIRouter(prefix="/api", tags=["chat"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _slugify_solution(label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    return slug[:64] or "general-fix"


@router.post("/chat", response_model=ChatResponse)
async def send_chat_message(
    payload: ChatRequest,
    hindsight: HindsightService = Depends(get_hindsight_service),
    groq: GroqService = Depends(get_groq_service),
) -> ChatResponse:
    """Customer message -> recall history -> Groq reply with X-Ray -> retain exchange."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        cust = await fetch_customer_row(conn, payload.customer_id)
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")

        ticket_id = payload.ticket_id
        if ticket_id:
            t_cur = await conn.execute(
                "SELECT id FROM tickets WHERE id = ? AND customer_id = ?",
                (ticket_id, payload.customer_id),
            )
            if not await t_cur.fetchone():
                raise HTTPException(status_code=404, detail="Ticket not found for customer")
        else:
            t_cur = await conn.execute(
                "SELECT id FROM tickets WHERE customer_id = ? ORDER BY updated_at DESC LIMIT 1",
                (payload.customer_id,),
            )
            t_row = await t_cur.fetchone()
            if t_row:
                ticket_id = t_row["id"]
            else:
                ticket_id = f"tkt-{uuid.uuid4().hex[:8]}"
                now = _now_iso()
                await conn.execute(
                    "INSERT INTO tickets (id, customer_id, subject, status, created_at, updated_at) VALUES (?, ?, ?, 'open', ?, ?)",
                    (ticket_id, payload.customer_id, payload.message[:60], now, now),
                )

        m_cur = await conn.execute(
            "SELECT role, content FROM messages WHERE ticket_id = ? ORDER BY created_at ASC",
            (ticket_id,),
        )
        recent_messages = [dict(r) for r in await m_cur.fetchall()]

        # 1. RECALL relevant customer memories from Hindsight
        await hindsight.ensure_bank(cust["bank_id"], cust["name"])
        recalled_memories, hindsight_ok = await hindsight.recall(
            bank_id=cust["bank_id"],
            query=payload.message,
        )

        # 2. GENERATE reply via Groq using recalled memories + X-Ray attribution
        try:
            reply_text, xray_spans, used_ids = await groq.generate_support_reply(
                customer=cust,
                recent_messages=recent_messages,
                customer_message=payload.message,
                recalled_memories=recalled_memories,
            )
        except GroqNotConfiguredError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

        # 2b. Analyze frustration & contradiction signals
        signal = await groq.analyze_customer_signal(
            customer=cust,
            customer_message=payload.message,
            recalled_memories=recalled_memories,
        )

        # 3. Persist both messages in SQLite
        cust_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
        agent_msg_id = f"msg-{uuid.uuid4().hex[:10]}"
        cust_ts = _now_iso()
        agent_ts = _now_iso()

        await conn.execute(
            """
            INSERT INTO messages (id, ticket_id, customer_id, role, content, created_at)
            VALUES (?, ?, ?, 'customer', ?, ?)
            """,
            (cust_msg_id, ticket_id, payload.customer_id, payload.message, cust_ts),
        )
        await conn.execute(
            """
            INSERT INTO messages (
                id, ticket_id, customer_id, role, content,
                xray_spans_json, recalled_memory_ids_json, created_at
            ) VALUES (?, ?, ?, 'agent', ?, ?, ?, ?)
            """,
            (
                agent_msg_id,
                ticket_id,
                payload.customer_id,
                reply_text,
                json.dumps([s.model_dump() for s in xray_spans]),
                json.dumps(used_ids or [m.id for m in recalled_memories]),
                agent_ts,
            ),
        )
        await conn.execute(
            "UPDATE tickets SET updated_at = ? WHERE id = ?",
            (agent_ts, ticket_id),
        )

        snap_id = f"fru-{uuid.uuid4().hex[:10]}"
        await conn.execute(
            """
            INSERT INTO frustration_snapshots (
                id, customer_id, ticket_id, score, sentiment_label, signals_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snap_id,
                payload.customer_id,
                ticket_id,
                signal["frustration_score"],
                signal["sentiment_label"],
                json.dumps(signal["signals"]),
                cust_ts,
            ),
        )
        frustration_out = FrustrationSnapshotOut(
            id=snap_id,
            score=signal["frustration_score"],
            sentiment_label=signal["sentiment_label"],
            signals=signal["signals"],
            created_at=cust_ts,
        )

        new_contradiction: ContradictionOut | None = None
        ctr_raw = signal.get("contradiction")
        if ctr_raw:
            ctr_id = f"ctr-{uuid.uuid4().hex[:10]}"
            await conn.execute(
                """
                INSERT INTO contradictions (
                    id, customer_id, message_id, field_name, existing_fact, new_claim, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    ctr_id,
                    payload.customer_id,
                    cust_msg_id,
                    str(ctr_raw.get("field_name", "other")),
                    str(ctr_raw.get("existing_fact", "")),
                    str(ctr_raw.get("new_claim", "")),
                    cust_ts,
                ),
            )
            c_rec = await (
                await conn.execute("SELECT * FROM contradictions WHERE id = ?", (ctr_id,))
            ).fetchone()
            new_contradiction = ContradictionOut(**dict(c_rec))

        # Clear wiped marker if new conversation creates fresh memories
        if cust.get("memory_wiped_at"):
            await conn.execute(
                "UPDATE customers SET memory_wiped_at = NULL WHERE id = ?",
                (payload.customer_id,),
            )

        await conn.commit()

        c_row = await (await conn.execute("SELECT * FROM messages WHERE id = ?", (cust_msg_id,))).fetchone()
        a_row = await (await conn.execute("SELECT * FROM messages WHERE id = ?", (agent_msg_id,))).fetchone()

    # 4. RETAIN the exchange in the customer's Hindsight bank
    retained_ok = await hindsight.retain(
        bank_id=cust["bank_id"],
        content=f"Customer asked: {payload.message}\nSupport agent replied: {reply_text}",
        context=f"ticket:{ticket_id}",
        timestamp=agent_ts,
        tags=["conversation"],
        metadata={"ticket_id": ticket_id, "message_id": agent_msg_id},
    )

    return ChatResponse(
        ticket_id=ticket_id,
        customer_message=row_to_message_out(c_row),
        agent_message=row_to_message_out(a_row),
        recalled_memories=recalled_memories,
        hindsight_status="connected" if (hindsight_ok and retained_ok) else "offline",
        new_contradiction=new_contradiction,
        frustration_snapshot=frustration_out,
    )


@router.post("/messages/{message_id}/feedback", response_model=FeedbackResponse)
async def submit_feedback(
    message_id: str,
    payload: FeedbackRequest,
    hindsight: HindsightService = Depends(get_hindsight_service),
) -> FeedbackResponse:
    """Record 'Did this fix it?' outcome (worked / failed) and retain to Hindsight."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        m_cur = await conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,))
        msg = await m_cur.fetchone()
        if not msg:
            raise HTTPException(status_code=404, detail="Message not found")
        if msg["role"] != "agent":
            raise HTTPException(status_code=400, detail="Feedback can only be recorded on agent replies")

        cust = await fetch_customer_row(conn, msg["customer_id"])
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")

        solution_label = (payload.solution_label or msg["content"][:72]).strip()
        solution_key = _slugify_solution(solution_label)
        now = _now_iso()

        await conn.execute(
            "UPDATE messages SET feedback_outcome = ?, feedback_solution = ? WHERE id = ?",
            (payload.outcome, solution_label, message_id),
        )
        await conn.execute(
            """
            INSERT INTO solution_outcomes (
                id, customer_id, message_id, solution_key, solution_label, outcome, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"out-{uuid.uuid4().hex[:10]}",
                msg["customer_id"],
                message_id,
                solution_key,
                solution_label,
                payload.outcome,
                now,
            ),
        )
        await conn.commit()

    verdict = "WORKED" if payload.outcome == "worked" else "FAILED"
    retained_ok = await hindsight.retain(
        bank_id=cust["bank_id"],
        content=f"Outcome update: Solution '{solution_label}' {verdict} for {cust['name']} regarding: {msg['content'][:220]}",
        context="solution_feedback",
        timestamp=now,
        tags=["outcome", payload.outcome],
        metadata={"solution_key": solution_key, "outcome": payload.outcome},
    )

    return FeedbackResponse(
        message_id=message_id,
        outcome=payload.outcome,
        solution_label=solution_label,
        retained_to_hindsight=retained_ok,
    )


@router.post("/messages/{message_id}/time-travel", response_model=TimeTravelResponse)
async def replay_time_travel(
    message_id: str,
    groq: GroqService = Depends(get_groq_service),
) -> TimeTravelResponse:
    """Replay an agent reply with memory OFF side-by-side to show Hindsight's impact."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        m_cur = await conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,))
        agent_msg = await m_cur.fetchone()
        if not agent_msg or agent_msg["role"] != "agent":
            raise HTTPException(status_code=404, detail="Agent message not found")

        p_cur = await conn.execute(
            """
            SELECT content FROM messages
            WHERE ticket_id = ? AND role = 'customer' AND created_at <= ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (agent_msg["ticket_id"], agent_msg["created_at"]),
        )
        cust_msg = await p_cur.fetchone()
        customer_prompt = cust_msg["content"] if cust_msg else "Please help with this support issue."

        recalled_ids = (
            json.loads(agent_msg["recalled_memory_ids_json"])
            if agent_msg["recalled_memory_ids_json"]
            else []
        )
        xray_spans = (
            json.loads(agent_msg["xray_spans_json"])
            if agent_msg["xray_spans_json"]
            else []
        )

        memory_off_reply = agent_msg["time_travel_content"]
        if not memory_off_reply:
            try:
                memory_off_reply = await groq.generate_time_travel_reply(customer_prompt)
            except GroqNotConfiguredError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc

            await conn.execute(
                "UPDATE messages SET time_travel_content = ? WHERE id = ?",
                (memory_off_reply, message_id),
            )
            await conn.commit()

        return TimeTravelResponse(
            message_id=message_id,
            customer_prompt=customer_prompt,
            memory_on_reply=agent_msg["content"],
            memory_off_reply=memory_off_reply,
            memories_used_count=max(len(recalled_ids), len(xray_spans)),
        )
