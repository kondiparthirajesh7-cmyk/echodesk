"""Milestone 3 tests: Fix Confidence decay, Reflect Briefing, Contradictions, Frustration Radar, Constellation, Forget Me."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings, get_settings
from app.dependencies import get_groq_service, get_hindsight_service
from app.main import app
from app.seed import seed_database
from app.services.hindsight_service import HindsightService
from app.services.intelligence import compute_fix_confidence


class FakeIntelligenceHindsightClient:
    """Stub covering areflect, alist_memories, adelete_bank, aretain."""

    def __init__(self) -> None:
        self.deleted_banks: list[str] = []
        self.retained: list[dict] = []
        self.wiped_banks: set[str] = set()

    async def aget_version(self):
        return SimpleNamespace(api_version="1.0.0", features={})

    async def areflect(self, bank_id: str, query: str, **kwargs):
        return SimpleNamespace(
            text="Synthesized briefing",
            structured_output={
                "who_they_are": "Marcus Vance at Northstar Freight (Enterprise). Direct executive style.",
                "recurring_issues": ["Okta SAML SSO lockouts"],
                "what_works": ["Re-upload Okta SHA-256 metadata XML"],
                "what_to_avoid": ["Never advise clearing browser cookies"],
            },
            based_on=[],
        )

    async def alist_memories(self, bank_id: str, limit: int = 100):
        if bank_id in self.wiped_banks:
            return SimpleNamespace(items=[], total=0, limit=limit, offset=0)
        return SimpleNamespace(
            items=[
                SimpleNamespace(
                    id="m-1",
                    text="Marcus hates canned apologies and clearing browser cookies.",
                    fact_type="world",
                    var_date="2026-12-01T10:00:00Z",
                    entities=[SimpleNamespace(name="Okta")],
                    tags=["preference"],
                ),
                SimpleNamespace(
                    id="m-2",
                    text="Solution 'Clear browser cache & cookies' FAILED twice.",
                    fact_type="experience",
                    var_date="2026-11-28T10:00:00Z",
                    entities=[SimpleNamespace(name="Okta")],
                    tags=["outcome", "failed"],
                ),
            ],
            total=2,
            limit=limit,
            offset=0,
        )

    async def aretain(self, bank_id: str, content: str, **kwargs):
        self.retained.append({"bank_id": bank_id, "content": content, **kwargs})
        return SimpleNamespace(success=True, bank_id=bank_id, items_count=1)

    async def adelete_bank(self, bank_id: str):
        self.deleted_banks.append(bank_id)
        self.wiped_banks.add(bank_id)
        return SimpleNamespace(success=True)

    async def aclose(self):
        return None


def test_fix_confidence_exponential_time_decay():
    """Recent outcomes must outweigh older outcomes with 21-day half-life."""
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    old_fail = {
        "solution_key": "restart-worker",
        "solution_label": "Restart worker pool",
        "outcome": "failed",
        "created_at": (now - timedelta(days=63)).isoformat(),
    }
    recent_work = {
        "solution_key": "restart-worker",
        "solution_label": "Restart worker pool",
        "outcome": "worked",
        "created_at": (now - timedelta(days=1)).isoformat(),
    }
    items = compute_fix_confidence([old_fail, recent_work], now=now, half_life_days=21.0)
    assert len(items) == 1
    assert items[0].confidence_pct > 85.0
    assert items[0].recommendation == "proven"


@pytest.fixture
async def intel_client(tmp_path, monkeypatch):
    db_file = tmp_path / "m3_test.db"
    test_settings = Settings(database_url=str(db_file), groq_api_key="gsk_test_fake")
    get_settings.cache_clear()
    monkeypatch.setattr("app.routers.customers.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.routers.intelligence.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    await seed_database(db_file)

    fake_hs_client = FakeIntelligenceHindsightClient()
    fake_hs_service = HindsightService(settings=test_settings, client=fake_hs_client)

    app.state.hindsight_service = fake_hs_service
    app.dependency_overrides[get_hindsight_service] = lambda: fake_hs_service

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_hs_client

    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_briefing_contradiction_constellation_and_forget_me(intel_client):
    client, fake_hs = intel_client

    # 1. Pre-Call Briefing + Frustration Radar on at-risk customer Marcus Vance
    brief_resp = await client.get("/api/customers/marcus-vance/briefing")
    assert brief_resp.status_code == 200
    bdata = brief_resp.json()
    assert bdata["briefing"]["source"] == "hindsight_reflect"
    assert "Northstar Freight" in bdata["briefing"]["who_they_are"]
    assert bdata["frustration_radar"]["at_risk"] is True
    assert bdata["frustration_radar"]["current_score"] == 88
    assert len(bdata["fix_confidence"]) >= 2

    # 2. Resolve Maya's pending location contradiction
    maya_brief = (await client.get("/api/customers/maya-lin/briefing")).json()
    pending_ctr = maya_brief["contradictions"][0]
    assert pending_ctr["status"] == "pending"

    res_resp = await client.post(
        f"/api/contradictions/{pending_ctr['id']}/resolve",
        json={"choice": "use_new"},
    )
    assert res_resp.status_code == 200
    assert res_resp.json()["status"] == "confirmed_new"
    assert any("Austin" in r["content"] for r in fake_hs.retained)

    maya_detail = (await client.get("/api/customers/maya-lin")).json()
    assert "Austin" in maya_detail["location"]

    # 3. Constellation graph for Marcus
    const_resp = await client.get("/api/customers/marcus-vance/constellation")
    assert const_resp.status_code == 200
    cdata = const_resp.json()
    assert cdata["source"] == "hindsight"
    assert len(cdata["nodes"]) == 3  # anchor + 2 memories
    assert any(e["relation"] == "shared_entity" for e in cdata["edges"])

    # 4. Forget Me wipes bank and leaves wiped constellation
    forget_resp = await client.delete("/api/customers/marcus-vance/memory")
    assert forget_resp.status_code == 200
    assert forget_resp.json()["bank_deleted"] is True
    assert "customer-marcus-vance" in fake_hs.deleted_banks

    wiped_const = (await client.get("/api/customers/marcus-vance/constellation")).json()
    assert wiped_const["source"] == "wiped"
    assert len(wiped_const["nodes"]) == 1
