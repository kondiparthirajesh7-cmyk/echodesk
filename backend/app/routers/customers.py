"""Customer, ticket, and Hindsight seed endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.db import get_db
from app.dependencies import get_hindsight_service
from app.repositories import fetch_customer_row, row_to_message_out
from app.schemas import CustomerDetail, CustomerSummary, TicketOut
from app.seed import DEMO_CUSTOMERS
from app.services.hindsight_service import HindsightService

router = APIRouter(prefix="/api/customers", tags=["customers"])


@router.get("", response_model=list[CustomerSummary])
async def list_customers() -> list[CustomerSummary]:
    """List all customers with latest frustration score and pending contradiction count."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        cur = await conn.execute("SELECT * FROM customers ORDER BY created_at, name")
        rows = await cur.fetchall()

        summaries: list[CustomerSummary] = []
        for row in rows:
            f_cur = await conn.execute(
                """
                SELECT score, sentiment_label
                FROM frustration_snapshots
                WHERE customer_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (row["id"],),
            )
            f_row = await f_cur.fetchone()

            c_cur = await conn.execute(
                """
                SELECT COUNT(*) FROM contradictions
                WHERE customer_id = ? AND status = 'pending'
                """,
                (row["id"],),
            )
            pending_cnt = (await c_cur.fetchone())[0]

            summaries.append(
                CustomerSummary(
                    id=row["id"],
                    name=row["name"],
                    email=row["email"],
                    company=row["company"],
                    plan=row["plan"],
                    location=row["location"],
                    bank_id=row["bank_id"],
                    avatar_initials=row["avatar_initials"],
                    memory_wiped_at=row["memory_wiped_at"],
                    latest_frustration_score=f_row["score"] if f_row else 0,
                    latest_sentiment=f_row["sentiment_label"] if f_row else "calm",
                    pending_contradictions=pending_cnt,
                )
            )
        return summaries


@router.get("/{customer_id}", response_model=CustomerDetail)
async def get_customer_detail(customer_id: str) -> CustomerDetail:
    """Fetch full customer profile, tickets, and message thread."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        cust = await fetch_customer_row(conn, customer_id)
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")

        f_cur = await conn.execute(
            """
            SELECT score, sentiment_label
            FROM frustration_snapshots
            WHERE customer_id = ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (customer_id,),
        )
        f_row = await f_cur.fetchone()

        c_cur = await conn.execute(
            "SELECT COUNT(*) FROM contradictions WHERE customer_id = ? AND status = 'pending'",
            (customer_id,),
        )
        pending_cnt = (await c_cur.fetchone())[0]

        t_cur = await conn.execute(
            "SELECT * FROM tickets WHERE customer_id = ? ORDER BY updated_at DESC",
            (customer_id,),
        )
        ticket_rows = await t_cur.fetchall()

        tickets: list[TicketOut] = []
        for t_row in ticket_rows:
            m_cur = await conn.execute(
                "SELECT * FROM messages WHERE ticket_id = ? ORDER BY created_at ASC",
                (t_row["id"],),
            )
            msg_rows = await m_cur.fetchall()
            tickets.append(
                TicketOut(
                    id=t_row["id"],
                    customer_id=t_row["customer_id"],
                    subject=t_row["subject"],
                    status=t_row["status"],
                    created_at=t_row["created_at"],
                    updated_at=t_row["updated_at"],
                    messages=[row_to_message_out(m) for m in msg_rows],
                )
            )

        return CustomerDetail(
            id=cust["id"],
            name=cust["name"],
            email=cust["email"],
            company=cust["company"],
            plan=cust["plan"],
            location=cust["location"],
            bank_id=cust["bank_id"],
            avatar_initials=cust["avatar_initials"],
            memory_wiped_at=cust["memory_wiped_at"],
            latest_frustration_score=f_row["score"] if f_row else 0,
            latest_sentiment=f_row["sentiment_label"] if f_row else "calm",
            pending_contradictions=pending_cnt,
            preferences=json.loads(cust["preferences_json"] or "{}"),
            tickets=tickets,
        )


@router.post("/{customer_id}/seed-hindsight")
async def seed_customer_hindsight(
    customer_id: str,
    hindsight: HindsightService = Depends(get_hindsight_service),
) -> dict[str, object]:
    """Ensure the customer's Hindsight bank exists and push seeded facts if empty."""
    demo = next((c for c in DEMO_CUSTOMERS if c["id"] == customer_id), None)
    if not demo:
        raise HTTPException(status_code=404, detail="Demo customer not found")

    bank_ok = await hindsight.ensure_bank(demo["bank_id"], demo["name"])
    if not bank_ok:
        raise HTTPException(status_code=503, detail="Hindsight server is unreachable")

    existing, listed_ok = await hindsight.list_memories(demo["bank_id"], limit=5)
    if listed_ok and len(existing) > 0:
        return {"bank_id": demo["bank_id"], "seeded": 0, "status": "already_populated"}

    retained = 0
    for fact_text, tag, days_ago in demo["memory_facts"]:
        ts = (
            (datetime.now(timezone.utc) - timedelta(days=days_ago))
            .replace(microsecond=0)
            .isoformat()
            .replace("+00:00", "Z")
        )
        ok = await hindsight.retain(
            bank_id=demo["bank_id"],
            content=fact_text,
            context=f"seeded_{tag}",
            timestamp=ts,
            tags=[tag, "seed"],
        )
        if ok:
            retained += 1

    return {"bank_id": demo["bank_id"], "seeded": retained, "status": "seeded"}
