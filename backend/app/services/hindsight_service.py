"""Hindsight (Vectorize) long-term memory client wrapper.

Uses verified async methods on `hindsight_client.Hindsight`:
- acreate_bank
- aretain
- arecall
- areflect
- alist_memories
- adelete_bank
- aget_version
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from hindsight_client import Hindsight

from app.config import Settings, get_settings
from app.schemas import RecalledMemory

logger = logging.getLogger(__name__)


def _stringify_date(val: Any) -> str | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.isoformat()
    return str(val)


def _extract_entity_names(entities: Any) -> list[str]:
    if not entities:
        return []
    names: list[str] = []
    for ent in entities:
        if isinstance(ent, str):
            names.append(ent)
        elif isinstance(ent, dict):
            name = ent.get("name") or ent.get("text") or ent.get("id")
            if name:
                names.append(str(name))
        else:
            name = getattr(ent, "name", None) or getattr(ent, "text", None) or getattr(ent, "id", None)
            if name:
                names.append(str(name))
    return names


class HindsightService:
    """Async wrapper around the official Hindsight Python SDK."""

    def __init__(self, settings: Settings | None = None, client: Hindsight | None = None) -> None:
        self._settings = settings or get_settings()
        self._client = client or Hindsight(
            base_url=self._settings.hindsight_base_url,
            api_key=self._settings.hindsight_api_key or None,
            timeout=30.0,
        )

    @property
    def client(self) -> Hindsight:
        return self._client

    async def check_health(self) -> bool:
        """Check whether the configured Hindsight server responds."""
        try:
            await self._client.aget_version()
            return True
        except Exception as exc:
            logger.debug("Hindsight health check failed: %s", exc)
            return False

    async def ensure_bank(self, bank_id: str, customer_name: str) -> bool:
        """Create or update a per-customer memory bank."""
        try:
            await self._client.acreate_bank(
                bank_id=bank_id,
                name=f"EchoDesk: {customer_name}",
                reflect_mission=(
                    "Synthesize concise, accurate customer support history, recurring issues, "
                    "proven fixes, failed workarounds to avoid, and communication preferences."
                ),
            )
            return True
        except Exception as exc:
            logger.warning("Hindsight acreate_bank failed for %s: %s", bank_id, exc)
            return False

    async def retain(
        self,
        bank_id: str,
        content: str,
        context: str | None = None,
        timestamp: str | None = None,
        metadata: dict[str, str] | None = None,
        tags: list[str] | None = None,
    ) -> bool:
        """Retain a memory item into the customer's bank."""
        try:
            await self._client.aretain(
                bank_id=bank_id,
                content=content,
                context=context,
                timestamp=timestamp,
                metadata=metadata,
                tags=tags,
            )
            return True
        except Exception as exc:
            logger.warning("Hindsight aretain failed for %s: %s", bank_id, exc)
            return False

    async def recall(
        self,
        bank_id: str,
        query: str,
        max_tokens: int = 2048,
        budget: str = "mid",
    ) -> tuple[list[RecalledMemory], bool]:
        """Recall relevant memories via Hindsight TEMPR search."""
        try:
            resp = await self._client.arecall(
                bank_id=bank_id,
                query=query,
                max_tokens=max_tokens,
                budget=budget,
                include_entities=True,
            )
            items: list[RecalledMemory] = []
            for item in getattr(resp, "results", None) or []:
                date_val = (
                    getattr(item, "occurred_start", None)
                    or getattr(item, "mentioned_at", None)
                )
                scores = getattr(item, "scores", None)
                score_val = None
                if isinstance(scores, dict):
                    score_val = scores.get("final") or scores.get("semantic")
                elif scores is not None:
                    score_val = getattr(scores, "final", None) or getattr(scores, "semantic", None)

                items.append(
                    RecalledMemory(
                        id=str(getattr(item, "id", "")),
                        text=str(getattr(item, "text", "")),
                        type=str(getattr(item, "type", "world") or "world"),
                        date=_stringify_date(date_val),
                        entities=_extract_entity_names(getattr(item, "entities", None)),
                        tags=list(getattr(item, "tags", None) or []),
                        score=float(score_val) if score_val is not None else None,
                    )
                )
            return items, True
        except Exception as exc:
            logger.warning("Hindsight arecall failed for %s: %s", bank_id, exc)
            return [], False

    async def reflect(
        self,
        bank_id: str,
        query: str,
        budget: str = "low",
        response_schema: dict[str, Any] | None = None,
    ) -> tuple[str | None, dict[str, Any] | None, bool]:
        """Synthesize reasoning over the customer's bank using areflect."""
        try:
            resp = await self._client.areflect(
                bank_id=bank_id,
                query=query,
                budget=budget,
                response_schema=response_schema,
                include_facts=True,
            )
            text = getattr(resp, "text", None)
            structured = getattr(resp, "structured_output", None)
            return text, structured, True
        except Exception as exc:
            logger.warning("Hindsight areflect failed for %s: %s", bank_id, exc)
            return None, None, False

    async def list_memories(self, bank_id: str, limit: int = 100) -> tuple[list[RecalledMemory], bool]:
        """List stored memory units in a customer's bank."""
        try:
            resp = await self._client.alist_memories(bank_id=bank_id, limit=limit)
            items: list[RecalledMemory] = []
            for item in getattr(resp, "items", None) or []:
                date_val = (
                    getattr(item, "var_date", None)
                    or getattr(item, "occurred_start", None)
                    or getattr(item, "mentioned_at", None)
                )
                items.append(
                    RecalledMemory(
                        id=str(getattr(item, "id", "")),
                        text=str(getattr(item, "text", "")),
                        type=str(getattr(item, "fact_type", "world") or "world"),
                        date=_stringify_date(date_val),
                        entities=_extract_entity_names(getattr(item, "entities", None)),
                        tags=list(getattr(item, "tags", None) or []),
                    )
                )
            return items, True
        except Exception as exc:
            logger.warning("Hindsight alist_memories failed for %s: %s", bank_id, exc)
            return [], False

    async def delete_bank(self, bank_id: str) -> bool:
        """Delete a customer's memory bank (Forget Me)."""
        try:
            await self._client.adelete_bank(bank_id=bank_id)
            return True
        except Exception as exc:
            logger.warning("Hindsight adelete_bank failed for %s: %s", bank_id, exc)
            return False

    async def aclose(self) -> None:
        await self._client.aclose()
