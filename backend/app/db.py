"""SQLite database initialization and connection helpers."""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import aiosqlite

from app.config import get_settings

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS customers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    company TEXT NOT NULL,
    plan TEXT NOT NULL,
    location TEXT NOT NULL,
    bank_id TEXT NOT NULL UNIQUE,
    avatar_initials TEXT NOT NULL,
    preferences_json TEXT NOT NULL DEFAULT '{}',
    memory_wiped_at TEXT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    ticket_id TEXT NOT NULL REFERENCES tickets(id) ON DELETE CASCADE,
    customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('customer', 'agent')),
    content TEXT NOT NULL,
    xray_spans_json TEXT NULL,
    recalled_memory_ids_json TEXT NULL,
    time_travel_content TEXT NULL,
    feedback_outcome TEXT NULL CHECK (feedback_outcome IN ('worked', 'failed')),
    feedback_solution TEXT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS solution_outcomes (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    message_id TEXT NULL REFERENCES messages(id) ON DELETE SET NULL,
    solution_key TEXT NOT NULL,
    solution_label TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('worked', 'failed')),
    notes TEXT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contradictions (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    message_id TEXT NULL,
    field_name TEXT NOT NULL,
    existing_fact TEXT NOT NULL,
    new_claim TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'confirmed_new', 'kept_old')),
    resolved_at TEXT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS frustration_snapshots (
    id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    ticket_id TEXT NULL,
    score INTEGER NOT NULL CHECK (score >= 0 AND score <= 100),
    sentiment_label TEXT NOT NULL,
    signals_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);
"""


async def init_db(db_path: Path | None = None) -> None:
    """Create tables if they do not exist."""
    target = db_path or get_settings().db_path
    target.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(target) as conn:
        await conn.executescript(SCHEMA_SQL)
        await conn.commit()


@asynccontextmanager
async def get_db(db_path: Path | None = None) -> AsyncIterator[aiosqlite.Connection]:
    """Yield an async SQLite connection with Row factory enabled."""
    target = db_path or get_settings().db_path
    conn = await aiosqlite.connect(target)
    conn.row_factory = aiosqlite.Row
    await conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
    finally:
        await conn.close()
