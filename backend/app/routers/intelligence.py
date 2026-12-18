"""Intelligence endpoints: Pre-Call Briefing, Fix Confidence, Frustration Radar, Contradictions, Constellation, Forget Me."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.db import get_db
from app.dependencies import get_hindsight_service
from app.repositories import fetch_customer_row
from app.schemas import (
    BriefingBundleOut,
    ConstellationOut,
    ContradictionOut,
    ContradictionResolveRequest,
    ForgetMeResponse,
)
from app.services.hindsight_service import HindsightService
from app.services.intelligence import (
    build_constellation,
    build_pre_call_briefing,
    compute_fix_confidence,
    compute_frustration_radar,
)

router = APIRouter(prefix="/api", tags=["intelligence"])


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


@router.get("/customers/{customer_id}/briefing", response_model=BriefingBundleOut)
async def get_customer_briefing(
    customer_id: str,
    hindsight: HindsightService = Depends(get_hindsight_service),
) -> BriefingBundleOut:
    """Return Pre-Call Briefing (reflect), Fix Confidence Meter, Frustration Radar, and Contradictions."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        cust = await fetch_customer_row(conn, customer_id)
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")

        o_cur = await conn.execute(
            "SELECT * FROM solution_outcomes WHERE customer_id = ? ORDER BY created_at ASC",
            (customer_id,),
        )
        outcomes = [dict(r) for r in await o_cur.fetchall()]

        f_cur = await conn.execute(
            "SELECT * FROM frustration_snapshots WHERE customer_id = ? ORDER BY created_at ASC",
            (customer_id,),
        )
        snapshots = [dict(r) for r in await f_cur.fetchall()]

        c_cur = await conn.execute(
            "SELECT * FROM contradictions WHERE customer_id = ? ORDER BY created_at DESC",
            (customer_id,),
        )
        contradictions = [ContradictionOut(**dict(r)) for r in await c_cur.fetchall()]

        t_cur = await conn.execute(
            "SELECT * FROM tickets WHERE customer_id = ? ORDER BY updated_at DESC",
            (customer_id,),
        )
        tickets = [dict(r) for r in await t_cur.fetchall()]

    fix_items = compute_fix_confidence(outcomes)
    frustration = compute_frustration_radar(snapshots)
    briefing = await build_pre_call_briefing(cust, fix_items, tickets, hindsight)

    return BriefingBundleOut(
        customer_id=customer_id,
        briefing=briefing,
        fix_confidence=fix_items,
        frustration_radar=frustration,
        contradictions=contradictions,
    )


@router.get("/customers/{customer_id}/constellation", response_model=ConstellationOut)
async def get_customer_constellation(
    customer_id: str,
    hindsight: HindsightService = Depends(get_hindsight_service),
) -> ConstellationOut:
    """Return interactive Memory Constellation graph nodes and edges."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        cust = await fetch_customer_row(conn, customer_id)
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")

        o_cur = await conn.execute(
            "SELECT * FROM solution_outcomes WHERE customer_id = ? ORDER BY created_at ASC",
            (customer_id,),
        )
        outcomes = [dict(r) for r in await o_cur.fetchall()]

        t_cur = await conn.execute(
            "SELECT * FROM tickets WHERE customer_id = ? ORDER BY updated_at DESC",
            (customer_id,),
        )
        tickets = [dict(r) for r in await t_cur.fetchall()]

        m_cur = await conn.execute(
            "SELECT * FROM messages WHERE customer_id = ? ORDER BY created_at ASC",
            (customer_id,),
        )
        messages = [dict(r) for r in await m_cur.fetchall()]

    fix_items = compute_fix_confidence(outcomes)
    return await build_constellation(cust, fix_items, tickets, messages, hindsight)


@router.post("/contradictions/{contradiction_id}/resolve", response_model=ContradictionOut)
async def resolve_contradiction(
    contradiction_id: str,
    payload: ContradictionResolveRequest,
    hindsight: HindsightService = Depends(get_hindsight_service),
) -> ContradictionOut:
    """Resolve a pending Contradiction Alert and retain the verified truth in Hindsight."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        cur = await conn.execute("SELECT * FROM contradictions WHERE id = ?", (contradiction_id,))
        ctr = await cur.fetchone()
        if not ctr:
            raise HTTPException(status_code=404, detail="Contradiction not found")

        cust = await fetch_customer_row(conn, ctr["customer_id"])
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")

        new_status = "confirmed_new" if payload.choice == "use_new" else "kept_old"
        now = _now_iso()

        await conn.execute(
            "UPDATE contradictions SET status = ?, resolved_at = ? WHERE id = ?",
            (new_status, now, contradiction_id),
        )

        if new_status == "confirmed_new":
            field = ctr["field_name"].lower()
            if field in ("plan", "location"):
                await conn.execute(
                    f"UPDATE customers SET {field} = ? WHERE id = ?",
                    (ctr["new_claim"], cust["id"]),
                )

        await conn.commit()
        updated = await (
            await conn.execute("SELECT * FROM contradictions WHERE id = ?", (contradiction_id,))
        ).fetchone()

    truth_statement = (
        f"Verified update for {cust['name']} ({ctr['field_name']}): {ctr['new_claim']} (supersedes '{ctr['existing_fact']}')."
        if new_status == "confirmed_new"
        else f"Verified fact for {cust['name']} ({ctr['field_name']}): '{ctr['existing_fact']}' remains accurate (disregard '{ctr['new_claim']}')."
    )
    await hindsight.retain(
        bank_id=cust["bank_id"],
        content=truth_statement,
        context="contradiction_resolution",
        timestamp=now,
        tags=["profile", "verified"],
    )

    return ContradictionOut(**dict(updated))


@router.delete("/customers/{customer_id}/memory", response_model=ForgetMeResponse)
async def forget_customer_memory(
    customer_id: str,
    hindsight: HindsightService = Depends(get_hindsight_service),
) -> ForgetMeResponse:
    """Forget Me: delete the customer's Hindsight memory bank and clear memory traces."""
    settings = get_settings()
    async with get_db(settings.db_path) as conn:
        cust = await fetch_customer_row(conn, customer_id)
        if not cust:
            raise HTTPException(status_code=404, detail="Customer not found")

        bank_deleted = await hindsight.delete_bank(cust["bank_id"])
        now = _now_iso()

        await conn.execute(
            "UPDATE customers SET memory_wiped_at = ?, preferences_json = '{}' WHERE id = ?",
            (now, customer_id),
        )
        await conn.execute(
            "UPDATE messages SET xray_spans_json = NULL, recalled_memory_ids_json = NULL WHERE customer_id = ?",
            (customer_id,),
        )
        await conn.execute(
            "DELETE FROM solution_outcomes WHERE customer_id = ?",
            (customer_id,),
        )
        await conn.execute(
            "DELETE FROM contradictions WHERE customer_id = ?",
            (customer_id,),
        )
        await conn.commit()

    return ForgetMeResponse(
        customer_id=customer_id,
        bank_id=cust["bank_id"],
        bank_deleted=bank_deleted,
        wiped_at=now,
    )
