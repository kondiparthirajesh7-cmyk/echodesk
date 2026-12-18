"""FastAPI entrypoint for EchoDesk."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import chat, customers, intelligence
from app.schemas import HealthResponse
from app.seed import seed_database
from app.services.groq_service import GroqService
from app.services.hindsight_service import HindsightService


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    await seed_database(settings.db_path)
    app.state.hindsight_service = HindsightService(settings=settings)
    app.state.groq_service = GroqService(settings=settings)
    try:
        yield
    finally:
        await app.state.hindsight_service.aclose()


app = FastAPI(
    title="EchoDesk API",
    description="AI customer support agent with long-term Hindsight memory",
    version="0.1.0",
    lifespan=lifespan,
)

settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(customers.router)
app.include_router(chat.router)
app.include_router(intelligence.router)


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
async def health_check() -> HealthResponse:
    """Report SQLite, Groq, and Hindsight connectivity."""
    cfg = get_settings()
    hs_ok = await app.state.hindsight_service.check_health()
    return HealthResponse(
        status="ok",
        database="sqlite",
        groq_configured=app.state.groq_service.is_configured,
        hindsight_connected=hs_ok,
        hindsight_url=cfg.hindsight_base_url,
    )
