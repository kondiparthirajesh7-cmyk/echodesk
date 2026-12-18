"""Milestone 2 tests: FastAPI core memory loop (recall -> reply -> retain, feedback, time-travel)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings, get_settings
from app.dependencies import get_groq_service, get_hindsight_service
from app.main import app
from app.schemas import RecalledMemory, XRaySpan
from app.seed import seed_database
from app.services.hindsight_service import HindsightService


class FakeHindsightClient:
    """In-memory stub matching verified hindsight_client.Hindsight async methods."""

    def __init__(self) -> None:
        self.created_banks: list[str] = []
        self.retained: list[dict] = []
        self.recalled_queries: list[dict] = []

    async def aget_version(self):
        return SimpleNamespace(api_version="1.0.0", features={})

    async def acreate_bank(self, bank_id: str, **kwargs):
        self.created_banks.append(bank_id)
        return SimpleNamespace(bank_id=bank_id)

    async def aretain(self, bank_id: str, content: str, **kwargs):
        self.retained.append({"bank_id": bank_id, "content": content, **kwargs})
        return SimpleNamespace(success=True, bank_id=bank_id, items_count=1)

    async def arecall(self, bank_id: str, query: str, **kwargs):
        self.recalled_queries.append({"bank_id": bank_id, "query": query})
        return SimpleNamespace(
            results=[
                SimpleNamespace(
                    id="mem-maya-42",
                    text="Maya uses Python FastAPI workers and exponential backoff with jitter resolved 429s.",
                    type="experience",
                    occurred_start="2026-12-10T10:00:00Z",
                    mentioned_at="2026-12-10T10:00:00Z",
                    entities=[SimpleNamespace(name="FastAPI")],
                    tags=["outcome"],
                    scores={"final": 0.92},
                )
            ]
        )

    async def alist_memories(self, bank_id: str, limit: int = 100):
        return SimpleNamespace(items=[], total=0, limit=limit, offset=0)

    async def aclose(self):
        return None


class FakeGroqService:
    """Deterministic stub for Groq LLM replies and time-travel."""

    is_configured = True

    async def generate_support_reply(self, customer, recent_messages, customer_message, recalled_memories):
        reply = "Use exponential backoff with jitter on your Python FastAPI workers."
        spans = [
            XRaySpan(
                phrase="exponential backoff with jitter",
                memory_id=recalled_memories[0].id,
                memory_text=recalled_memories[0].text,
                memory_date=recalled_memories[0].date,
                memory_type=recalled_memories[0].type,
            )
        ]
        return reply, spans, [recalled_memories[0].id]

    async def generate_time_travel_reply(self, customer_message: str) -> str:
        return "Please check your server logs and try restarting the service."

    async def analyze_customer_signal(self, customer, customer_message, recalled_memories):
        return {
            "frustration_score": 25,
            "sentiment_label": "calm",
            "signals": ["Technical follow-up"],
            "contradiction": None,
        }


@pytest.fixture
async def api_client(tmp_path, monkeypatch):
    db_file = tmp_path / "m2_test.db"
    test_settings = Settings(database_url=str(db_file), groq_api_key="gsk_test_fake")
    get_settings.cache_clear()
    monkeypatch.setattr("app.routers.customers.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.routers.chat.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.main.get_settings", lambda: test_settings)

    await seed_database(db_file)

    fake_hs_client = FakeHindsightClient()
    fake_hs_service = HindsightService(settings=test_settings, client=fake_hs_client)
    fake_groq = FakeGroqService()

    app.state.hindsight_service = fake_hs_service
    app.state.groq_service = fake_groq
    app.dependency_overrides[get_hindsight_service] = lambda: fake_hs_service
    app.dependency_overrides[get_groq_service] = lambda: fake_groq

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, fake_hs_client

    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_customers_and_health(api_client):
    client, _ = api_client
    health = await client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["hindsight_connected"] is True

    custs = await client.get("/api/customers")
    assert custs.status_code == 200
    assert len(custs.json()) == 3

    detail = await client.get("/api/customers/maya-lin")
    assert detail.status_code == 200
    assert detail.json()["bank_id"] == "customer-maya-lin"


@pytest.mark.asyncio
async def test_chat_feedback_and_time_travel_flow(api_client):
    client, fake_hs = api_client

    # 1. Send customer message -> recall -> reply with X-Ray -> retain
    chat_resp = await client.post(
        "/api/chat",
        json={"customer_id": "maya-lin", "message": "We are seeing 429 bursts again."},
    )
    assert chat_resp.status_code == 200
    data = chat_resp.json()
    assert data["hindsight_status"] == "connected"
    assert len(data["recalled_memories"]) == 1
    assert data["agent_message"]["xray_spans"][0]["phrase"] == "exponential backoff with jitter"
    assert fake_hs.recalled_queries[0]["bank_id"] == "customer-maya-lin"
    assert len(fake_hs.retained) == 1
    assert "429 bursts" in fake_hs.retained[0]["content"]

    agent_msg_id = data["agent_message"]["id"]

    # 2. Submit "Did this fix it?" feedback -> retain outcome
    fb_resp = await client.post(
        f"/api/messages/{agent_msg_id}/feedback",
        json={"outcome": "worked", "solution_label": "Exponential backoff with jitter"},
    )
    assert fb_resp.status_code == 200
    assert fb_resp.json()["retained_to_hindsight"] is True
    assert len(fake_hs.retained) == 2
    assert "WORKED" in fake_hs.retained[1]["content"]

    # 3. Time-Travel replay (memory OFF vs memory ON)
    tt_resp = await client.post(f"/api/messages/{agent_msg_id}/time-travel")
    assert tt_resp.status_code == 200
    tt_data = tt_resp.json()
    assert "FastAPI" in tt_data["memory_on_reply"]
    assert "restarting the service" in tt_data["memory_off_reply"]
    assert tt_data["memories_used_count"] == 1
