"""Milestone 1 tests: SQLite schema, idempotent seeding, and configuration."""

import pytest

from app.db import get_db
from app.seed import seed_database


@pytest.mark.asyncio
async def test_seed_creates_three_demo_customers(tmp_path):
    db_file = tmp_path / "test_echodesk.db"
    counts = await seed_database(db_file)

    assert counts["customers"] == 3
    assert counts["tickets"] == 4
    assert counts["messages"] == 8
    assert counts["outcomes"] == 12

    # Second run is idempotent
    second_counts = await seed_database(db_file)
    assert second_counts["customers"] == 0

    async with get_db(db_file) as conn:
        cur = await conn.execute("SELECT id, bank_id, plan FROM customers ORDER BY id")
        rows = [dict(r) for r in await cur.fetchall()]
        assert [r["id"] for r in rows] == ["elena-rostova", "marcus-vance", "maya-lin"]
        assert all(r["bank_id"] == f"customer-{r['id']}" for r in rows)

        cur = await conn.execute("SELECT COUNT(*) FROM contradictions WHERE status = 'pending'")
        pending_ctr = (await cur.fetchone())[0]
        assert pending_ctr == 1

        cur = await conn.execute(
            "SELECT score, sentiment_label FROM frustration_snapshots WHERE customer_id = 'marcus-vance' ORDER BY created_at"
        )
        marcus_scores = [(r["score"], r["sentiment_label"]) for r in await cur.fetchall()]
        assert len(marcus_scores) == 4
        assert marcus_scores[-1] == (88, "critical")
