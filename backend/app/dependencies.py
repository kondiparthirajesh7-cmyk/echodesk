"""FastAPI dependency providers."""

from fastapi import Request

from app.services.groq_service import GroqService
from app.services.hindsight_service import HindsightService


def get_hindsight_service(request: Request) -> HindsightService:
    return request.app.state.hindsight_service


def get_groq_service(request: Request) -> GroqService:
    return request.app.state.groq_service
