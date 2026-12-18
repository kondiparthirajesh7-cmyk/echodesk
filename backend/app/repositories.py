"""Shared SQLite query and row-mapping helpers."""

from __future__ import annotations

import json
from typing import Any

import aiosqlite

from app.schemas import MessageOut, XRaySpan


def row_to_message_out(row: aiosqlite.Row) -> MessageOut:
    """Convert a SQLite messages row into a MessageOut schema."""
    raw_spans = json.loads(row["xray_spans_json"]) if row["xray_spans_json"] else []
    raw_recalled = (
        json.loads(row["recalled_memory_ids_json"]) if row["recalled_memory_ids_json"] else []
    )
    return MessageOut(
        id=row["id"],
        ticket_id=row["ticket_id"],
        customer_id=row["customer_id"],
        role=row["role"],
        content=row["content"],
        xray_spans=[XRaySpan(**s) for s in raw_spans],
        recalled_memory_ids=raw_recalled,
        time_travel_content=row["time_travel_content"],
        feedback_outcome=row["feedback_outcome"],
        feedback_solution=row["feedback_solution"],
        created_at=row["created_at"],
    )


async def fetch_customer_row(conn: aiosqlite.Connection, customer_id: str) -> dict[str, Any] | None:
    """Fetch a customer row as a plain dict, or None if not found."""
    cur = await conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
    row = await cur.fetchone()
    return dict(row) if row else None
