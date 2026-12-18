"""Seed 3 demo customers with realistic multi-visit support history."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.db import get_db, init_db


def _iso_days_ago(days: int, hours: int = 0) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days, hours=hours)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


DEMO_CUSTOMERS = [
    {
        "id": "maya-lin",
        "name": "Maya Lin",
        "email": "maya@acmerobotics.io",
        "company": "Acme Robotics",
        "plan": "Pro",
        "location": "San Francisco, CA",
        "bank_id": "customer-maya-lin",
        "avatar_initials": "ML",
        "preferences": {
            "communication_style": "Direct, CLI/curl examples preferred, skip marketing fluff",
            "timezone": "America/Los_Angeles",
            "stack": "Python FastAPI + Linux workers",
        },
        "tickets": [
            {
                "id": "tkt-maya-1",
                "subject": "Webhook HMAC verification 401 errors",
                "status": "resolved",
                "days_ago": 14,
                "messages": [
                    {
                        "id": "msg-maya-1",
                        "role": "customer",
                        "content": "Our FastAPI listener is throwing 401 on webhook deliveries after rotating the signing secret.",
                        "days_ago": 14,
                        "hours": 2,
                    },
                    {
                        "id": "msg-maya-2",
                        "role": "agent",
                        "content": "Check that you compute the HMAC-SHA256 digest over the raw request body bytes (`await request.body()`) rather than re-serialized JSON.",
                        "feedback_outcome": "worked",
                        "feedback_solution": "HMAC over raw request bytes",
                        "days_ago": 14,
                        "hours": 1,
                    },
                ],
            },
            {
                "id": "tkt-maya-2",
                "subject": "Burst queue rate limits & delivery latency",
                "status": "open",
                "days_ago": 3,
                "messages": [
                    {
                        "id": "msg-maya-3",
                        "role": "customer",
                        "content": "Telemetry bursts are hitting 429s on the ingest endpoint. Also we moved our main engineering office from San Francisco to Austin last week.",
                        "days_ago": 3,
                        "hours": 3,
                    },
                    {
                        "id": "msg-maya-4",
                        "role": "agent",
                        "content": "Given your Python FastAPI workers, switch from fixed 1s retries to exponential backoff with jitter (`base=0.5s, cap=16s`) and raise batch size to 50.",
                        "xray_spans": [
                            {
                                "phrase": "Python FastAPI workers",
                                "memory_id": "seed-maya-stack",
                                "memory_text": "Maya uses Python FastAPI + Linux workers and prefers direct CLI/code fixes.",
                                "memory_date": _iso_days_ago(14),
                                "memory_type": "world",
                            },
                            {
                                "phrase": "exponential backoff with jitter",
                                "memory_id": "seed-maya-backoff",
                                "memory_text": "Exponential backoff with jitter resolved burst throttling earlier; cache clearing did not.",
                                "memory_date": _iso_days_ago(10),
                                "memory_type": "experience",
                            },
                        ],
                        "feedback_outcome": "worked",
                        "feedback_solution": "Exponential backoff with jitter",
                        "days_ago": 3,
                        "hours": 2,
                    },
                ],
            },
        ],
        "outcomes": [
            ("webhook-raw-hmac", "HMAC over raw request bytes", "worked", "Verified in FastAPI middleware", 14),
            ("clear-worker-cache", "Clear local Redis worker cache", "failed", "Did not stop 429 bursts", 35),
            ("exponential-backoff", "Exponential backoff with jitter", "worked", "Reduced 429s to zero", 10),
            ("exponential-backoff", "Exponential backoff with jitter", "worked", "Confirmed stable under 5x burst", 3),
        ],
        "contradictions": [
            {
                "id": "ctr-maya-1",
                "message_id": "msg-maya-3",
                "field_name": "location",
                "existing_fact": "San Francisco, CA",
                "new_claim": "Moved main engineering office to Austin, TX",
                "status": "pending",
                "days_ago": 3,
            }
        ],
        "frustration": [
            (18, "calm", ["Curious inquiry", "Clear technical repro"], 35),
            (24, "mild", ["Repeated 429s during burst"], 14),
            (21, "calm", ["Appreciated concise fix"], 3),
        ],
        "memory_facts": [
            ("Maya Lin works at Acme Robotics on the Pro plan, based in San Francisco, CA.", "profile", 45),
            ("Maya prefers direct technical answers with curl or Python FastAPI examples and dislikes marketing fluff.", "preference", 30),
            ("Solution 'HMAC over raw request bytes' WORKED for Maya's webhook 401 issue.", "outcome", 14),
            ("Solution 'Clear local Redis worker cache' FAILED for Maya's 429 burst throttling.", "outcome", 35),
            ("Solution 'Exponential backoff with jitter' WORKED twice for Maya's telemetry burst 429s.", "outcome", 3),
            ("Maya mentioned moving Acme Robotics' engineering office from San Francisco to Austin.", "update", 3),
        ],
    },
    {
        "id": "marcus-vance",
        "name": "Marcus Vance",
        "email": "mvance@northstarfreight.com",
        "company": "Northstar Freight",
        "plan": "Enterprise",
        "location": "Chicago, IL",
        "bank_id": "customer-marcus-vance",
        "avatar_initials": "MV",
        "preferences": {
            "communication_style": "Executive summary first, concrete ETA, no canned apologies",
            "timezone": "America/Chicago",
            "stack": "Okta SAML SSO + Windows Enterprise fleet",
        },
        "tickets": [
            {
                "id": "tkt-marcus-1",
                "subject": "Okta SAML SSO login loop for dispatch team",
                "status": "escalated",
                "days_ago": 2,
                "messages": [
                    {
                        "id": "msg-marcus-1",
                        "role": "customer",
                        "content": "This is the third time this month our dispatchers got locked out of Okta SSO after a cert refresh. Do NOT tell me to clear browser cookies again.",
                        "days_ago": 2,
                        "hours": 4,
                    },
                    {
                        "id": "msg-marcus-2",
                        "role": "agent",
                        "content": "Understood — skipping browser cache steps. Your Okta tenant requires SHA-256 assertion signing and explicit re-upload of the IdP metadata XML with the new X.509 cert.",
                        "xray_spans": [
                            {
                                "phrase": "skipping browser cache steps",
                                "memory_id": "seed-marcus-cache-fail",
                                "memory_text": "Clearing browser cache/cookies FAILED twice for Marcus and triggered frustration.",
                                "memory_date": _iso_days_ago(21),
                                "memory_type": "experience",
                            },
                            {
                                "phrase": "SHA-256 assertion signing",
                                "memory_id": "seed-marcus-sha256",
                                "memory_text": "Northstar Freight's Okta tenant breaks on legacy SHA-1 certs and needs SHA-256 metadata XML.",
                                "memory_date": _iso_days_ago(11),
                                "memory_type": "world",
                            },
                        ],
                        "feedback_outcome": "failed",
                        "feedback_solution": "Re-upload Okta SHA-256 metadata XML",
                        "days_ago": 2,
                        "hours": 3,
                    },
                ],
            }
        ],
        "outcomes": [
            ("clear-browser-cookies", "Clear browser cache & cookies", "failed", "Did not fix Okta SAML loop", 42),
            ("clear-browser-cookies", "Clear browser cache & cookies", "failed", "Wasted 20 minutes on call", 21),
            ("reupload-idp-xml", "Re-upload Okta SHA-256 metadata XML", "worked", "Restored dispatch logins", 25),
            ("reupload-idp-xml", "Re-upload Okta SHA-256 metadata XML", "failed", "Clock skew still rejected assertions", 2),
        ],
        "contradictions": [],
        "frustration": [
            (32, "mild", ["First SSO outage"], 42),
            (54, "frustrated", ["Repeated cookie advice failed"], 25),
            (74, "frustrated", ["Second lockout in same month"], 11),
            (88, "critical", ["Third lockout", "Explicit anger at canned steps", "Churn risk"], 2),
        ],
        "memory_facts": [
            ("Marcus Vance is VP of Operations at Northstar Freight on the Enterprise plan in Chicago, IL.", "profile", 60),
            ("Marcus uses Okta SAML SSO for a 140-person freight dispatch team.", "profile", 45),
            ("Marcus hates canned apologies and gets angry if asked to clear browser cookies or cache.", "preference", 21),
            ("Solution 'Clear browser cache & cookies' FAILED twice for Marcus's Okta SSO lockout.", "outcome", 21),
            ("Solution 'Re-upload Okta SHA-256 metadata XML' WORKED 25 days ago, then FAILED 2 days ago due to assertion clock skew.", "outcome", 2),
        ],
    },
    {
        "id": "elena-rostova",
        "name": "Elena Rostova",
        "email": "elena@atelierstudio.de",
        "company": "Atelier Studio",
        "plan": "Starter",
        "location": "Berlin, Germany",
        "bank_id": "customer-elena-rostova",
        "avatar_initials": "ER",
        "preferences": {
            "communication_style": "Warm, visual dashboard steps (no terminal/CLI)",
            "timezone": "Europe/Berlin",
            "stack": "Cloudflare DNS + Webflow frontend",
        },
        "tickets": [
            {
                "id": "tkt-elena-1",
                "subject": "Custom domain SSL & client invoice PDF fonts",
                "status": "open",
                "days_ago": 5,
                "messages": [
                    {
                        "id": "msg-elena-1",
                        "role": "customer",
                        "content": "Hi! Our client portal custom domain certificate is stuck on Pending again after adding a subdomain.",
                        "days_ago": 5,
                        "hours": 5,
                    },
                    {
                        "id": "msg-elena-2",
                        "role": "agent",
                        "content": "In your Cloudflare dashboard, set the new subdomain CNAME proxy status to DNS-Only (grey cloud) for 5 minutes so ACME validation completes cleanly.",
                        "xray_spans": [
                            {
                                "phrase": "Cloudflare dashboard",
                                "memory_id": "seed-elena-cf",
                                "memory_text": "Elena manages DNS in Cloudflare and prefers visual UI instructions over CLI.",
                                "memory_date": _iso_days_ago(20),
                                "memory_type": "world",
                            },
                            {
                                "phrase": "DNS-Only (grey cloud)",
                                "memory_id": "seed-elena-grey",
                                "memory_text": "Setting Cloudflare CNAME to DNS-Only (grey cloud) fixed her SSL issuance previously.",
                                "memory_date": _iso_days_ago(18),
                                "memory_type": "experience",
                            },
                        ],
                        "feedback_outcome": "worked",
                        "feedback_solution": "Cloudflare CNAME DNS-Only (grey cloud)",
                        "days_ago": 5,
                        "hours": 4,
                    },
                ],
            }
        ],
        "outcomes": [
            ("toggle-universal-ssl", "Toggle Cloudflare Universal SSL", "failed", "Certificate remained stuck", 30),
            ("cloudflare-dns-only", "Cloudflare CNAME DNS-Only (grey cloud)", "worked", "Issued SSL within 3 minutes", 18),
            ("cloudflare-dns-only", "Cloudflare CNAME DNS-Only (grey cloud)", "worked", "Issued subdomain SSL cleanly", 5),
            ("pdf-embed-woff2", "Switch invoice template to embedded WOFF2", "worked", "Fixed missing umlauts in German PDFs", 12),
        ],
        "contradictions": [],
        "frustration": [
            (15, "calm", ["Polite initial onboarding"], 30),
            (22, "calm", ["Minor SSL delay"], 18),
            (16, "calm", ["Happy with dashboard steps"], 5),
        ],
        "memory_facts": [
            ("Elena Rostova leads Atelier Studio in Berlin, Germany on the Starter plan.", "profile", 40),
            ("Elena prefers warm, step-by-step dashboard instructions and avoids CLI terminal commands.", "preference", 30),
            ("Atelier Studio uses Cloudflare DNS and generates German-language PDF invoices (needs UTF-8 / embedded WOFF2 fonts).", "profile", 20),
            ("Solution 'Toggle Cloudflare Universal SSL' FAILED for Elena's custom domain SSL.", "outcome", 30),
            ("Solution 'Cloudflare CNAME DNS-Only (grey cloud)' WORKED twice for Elena's SSL issuance.", "outcome", 5),
        ],
    },
]


async def seed_database(db_path: Path | None = None, reset: bool = False) -> dict[str, int]:
    """Initialize SQLite schema and insert the 3 demo customers if empty (or when reset=True)."""
    await init_db(db_path)

    counts = {"customers": 0, "tickets": 0, "messages": 0, "outcomes": 0}

    async with get_db(db_path) as conn:
        if reset:
            await conn.executescript(
                """
                DELETE FROM frustration_snapshots;
                DELETE FROM contradictions;
                DELETE FROM solution_outcomes;
                DELETE FROM messages;
                DELETE FROM tickets;
                DELETE FROM customers;
                """
            )
            await conn.commit()

        cursor = await conn.execute("SELECT COUNT(*) FROM customers")
        existing = (await cursor.fetchone())[0]
        if existing > 0 and not reset:
            return counts

        for cust in DEMO_CUSTOMERS:
            await conn.execute(
                """
                INSERT INTO customers (
                    id, name, email, company, plan, location, bank_id,
                    avatar_initials, preferences_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cust["id"],
                    cust["name"],
                    cust["email"],
                    cust["company"],
                    cust["plan"],
                    cust["location"],
                    cust["bank_id"],
                    cust["avatar_initials"],
                    json.dumps(cust["preferences"]),
                    _iso_days_ago(60),
                ),
            )
            counts["customers"] += 1

            for tkt in cust["tickets"]:
                await conn.execute(
                    """
                    INSERT INTO tickets (id, customer_id, subject, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tkt["id"],
                        cust["id"],
                        tkt["subject"],
                        tkt["status"],
                        _iso_days_ago(tkt["days_ago"], 5),
                        _iso_days_ago(tkt["days_ago"], 1),
                    ),
                )
                counts["tickets"] += 1

                for msg in tkt["messages"]:
                    await conn.execute(
                        """
                        INSERT INTO messages (
                            id, ticket_id, customer_id, role, content,
                            xray_spans_json, feedback_outcome, feedback_solution, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            msg["id"],
                            tkt["id"],
                            cust["id"],
                            msg["role"],
                            msg["content"],
                            json.dumps(msg.get("xray_spans")) if msg.get("xray_spans") else None,
                            msg.get("feedback_outcome"),
                            msg.get("feedback_solution"),
                            _iso_days_ago(msg["days_ago"], msg.get("hours", 0)),
                        ),
                    )
                    counts["messages"] += 1

            for idx, (sol_key, sol_label, outcome, notes, days_ago) in enumerate(cust["outcomes"]):
                await conn.execute(
                    """
                    INSERT INTO solution_outcomes (
                        id, customer_id, message_id, solution_key, solution_label,
                        outcome, notes, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"out-{cust['id']}-{idx + 1}",
                        cust["id"],
                        None,
                        sol_key,
                        sol_label,
                        outcome,
                        notes,
                        _iso_days_ago(days_ago),
                    ),
                )
                counts["outcomes"] += 1

            for ctr in cust["contradictions"]:
                await conn.execute(
                    """
                    INSERT INTO contradictions (
                        id, customer_id, message_id, field_name,
                        existing_fact, new_claim, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ctr["id"],
                        cust["id"],
                        ctr.get("message_id"),
                        ctr["field_name"],
                        ctr["existing_fact"],
                        ctr["new_claim"],
                        ctr["status"],
                        _iso_days_ago(ctr["days_ago"]),
                    ),
                )

            for idx, (score, label, signals, days_ago) in enumerate(cust["frustration"]):
                await conn.execute(
                    """
                    INSERT INTO frustration_snapshots (
                        id, customer_id, ticket_id, score, sentiment_label, signals_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        f"fru-{cust['id']}-{idx + 1}",
                        cust["id"],
                        cust["tickets"][0]["id"],
                        score,
                        label,
                        json.dumps(signals),
                        _iso_days_ago(days_ago),
                    ),
                )

        await conn.commit()

    return counts


if __name__ == "__main__":
    import asyncio

    result = asyncio.run(seed_database())
    print("Seeded EchoDesk SQLite:", result)

