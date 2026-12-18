"""Groq LLM service for memory-grounded replies, X-Ray attribution, and Time-Travel."""

from __future__ import annotations

import json
import logging
from typing import Any

from groq import AsyncGroq

from app.config import Settings, get_settings
from app.schemas import RecalledMemory, XRaySpan

logger = logging.getLogger(__name__)


class GroqNotConfiguredError(RuntimeError):
    """Raised when GROQ_API_KEY is missing or placeholder."""


def _is_valid_key(api_key: str) -> bool:
    return bool(api_key and not api_key.startswith("gsk_your_"))


def _build_xray_spans(
    reply_text: str,
    raw_attributions: list[dict[str, Any]],
    memory_map: dict[str, RecalledMemory],
) -> tuple[list[XRaySpan], list[str]]:
    """Validate LLM-provided X-Ray phrase attributions against the actual reply and recalled memories."""
    spans: list[XRaySpan] = []
    seen_phrases: set[str] = set()
    used_ids: list[str] = []

    for attr in raw_attributions:
        phrase = str(attr.get("phrase", "")).strip()
        mem_id = str(attr.get("memory_id", "")).strip()
        if not phrase or not mem_id or mem_id not in memory_map:
            continue
        if phrase in seen_phrases:
            continue
        if phrase not in reply_text:
            # Case-insensitive check to recover exact substring casing from reply_text
            idx = reply_text.lower().find(phrase.lower())
            if idx == -1:
                continue
            phrase = reply_text[idx : idx + len(phrase)]

        mem = memory_map[mem_id]
        seen_phrases.add(phrase)
        if mem_id not in used_ids:
            used_ids.append(mem_id)
        spans.append(
            XRaySpan(
                phrase=phrase,
                memory_id=mem.id,
                memory_text=mem.text,
                memory_date=mem.date,
                memory_type=mem.type,
            )
        )

    return spans, used_ids


class GroqService:
    """Async Groq chat completion client."""

    def __init__(self, settings: Settings | None = None, client: AsyncGroq | None = None) -> None:
        self._settings = settings or get_settings()
        self._client = client
        if self._client is None and _is_valid_key(self._settings.groq_api_key):
            self._client = AsyncGroq(api_key=self._settings.groq_api_key)

    @property
    def is_configured(self) -> bool:
        return self._client is not None

    def _require_client(self) -> AsyncGroq:
        if self._client is None:
            raise GroqNotConfiguredError(
                "GROQ_API_KEY is not configured. Add a valid key to .env to generate live replies."
            )
        return self._client

    async def generate_support_reply(
        self,
        customer: dict[str, Any],
        recent_messages: list[dict[str, Any]],
        customer_message: str,
        recalled_memories: list[RecalledMemory],
    ) -> tuple[str, list[XRaySpan], list[str]]:
        """Generate a memory-aware support reply and Memory X-Ray spans."""
        client = self._require_client()

        memory_map = {m.id: m for m in recalled_memories if m.id}
        memory_lines = [
            f"- [id={m.id}] ({m.type}, date={m.date or 'unknown'}): {m.text}"
            for m in recalled_memories
        ]
        memory_block = "\n".join(memory_lines) if memory_lines else "No prior memories recalled."

        history_lines = [
            f"{'Customer' if m['role'] == 'customer' else 'Agent'}: {m['content']}"
            for m in recent_messages[-6:]
        ]
        history_block = "\n".join(history_lines) if history_lines else "No prior turns in this ticket."

        system_prompt = (
            "You are EchoDesk, a senior customer support engineer with persistent customer memory.\n"
            "Write a clear, empathetic, actionable reply tailored to this customer's history and style.\n"
            "If a past solution FAILED for this customer, explicitly avoid repeating it and explain why.\n"
            "Return STRICT JSON with keys:\n"
            '  "reply": string (concise, helpful response),\n'
            '  "xray_attributions": array of {"phrase": exact substring copied verbatim from reply, "memory_id": id from recalled memories}\n'
            "Include 1-4 xray_attributions whenever your reply uses a recalled fact, preference, or past fix."
        )

        user_prompt = (
            f"Customer: {customer['name']} ({customer['company']}, Plan: {customer['plan']}, Location: {customer['location']})\n"
            f"Recalled Memories:\n{memory_block}\n\n"
            f"Recent Conversation:\n{history_block}\n\n"
            f"New Customer Message:\n{customer_message}"
        )

        completion = await client.chat.completions.create(
            model=self._settings.groq_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.3,
            response_format={"type": "json_object"},
        )

        raw = completion.choices[0].message.content or "{}"
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return raw, [], []

        reply_text = str(parsed.get("reply") or raw).strip()
        raw_attrs = parsed.get("xray_attributions") or []
        if not isinstance(raw_attrs, list):
            raw_attrs = []

        spans, used_ids = _build_xray_spans(reply_text, raw_attrs, memory_map)
        return reply_text, spans, used_ids

    async def generate_time_travel_reply(
        self,
        customer_message: str,
    ) -> str:
        """Generate a generic reply with memory OFF (no customer profile, history, or Hindsight)."""
        client = self._require_client()

        system_prompt = (
            "You are a standard stateless customer support agent with NO prior context about this customer, "
            "their tech stack, their communication preferences, or what fixes worked/failed before. "
            "Give a polite, generic troubleshooting reply."
        )

        completion = await client.chat.completions.create(
            model=self._settings.groq_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": customer_message},
            ],
            temperature=0.3,
        )
        return (completion.choices[0].message.content or "").strip()

    async def analyze_customer_signal(
        self,
        customer: dict[str, Any],
        customer_message: str,
        recalled_memories: list[RecalledMemory],
    ) -> dict[str, Any]:
        """Score customer frustration (0-100) and detect contradictions with stored facts."""
        client = self._require_client()

        known_facts = [
            f"Plan: {customer['plan']}",
            f"Location: {customer['location']}",
            *[f"Memory: {m.text}" for m in recalled_memories[:8]],
        ]
        system_prompt = (
            "Analyze the customer's latest message for (1) frustration level and (2) factual contradictions "
            "against their stored profile/memories (such as changed plan tier, changed city/address, changed tech stack).\n"
            "Return STRICT JSON with:\n"
            '  "frustration_score": integer 0-100,\n'
            '  "sentiment_label": one of "calm", "mild", "frustrated", "critical",\n'
            '  "signals": array of 1-3 short phrases describing tone,\n'
            '  "contradiction": null OR {"field_name": "plan"|"location"|"stack"|"other", "existing_fact": string, "new_claim": string}'
        )
        user_prompt = (
            f"Stored Facts:\n" + "\n".join(known_facts) + f"\n\nNew Message:\n{customer_message}"
        )

        completion = await client.chat.completions.create(
            model=self._settings.groq_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            response_format={"type": "json_object"},
        )
        raw = completion.choices[0].message.content or "{}"
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {
                "frustration_score": 25,
                "sentiment_label": "calm",
                "signals": ["Neutral message"],
                "contradiction": None,
            }

        score = max(0, min(100, int(data.get("frustration_score", 25))))
        label = str(data.get("sentiment_label", "calm"))
        if label not in ("calm", "mild", "frustrated", "critical"):
            label = "critical" if score >= 75 else "frustrated" if score >= 55 else "mild" if score >= 30 else "calm"

        signals = [str(s) for s in (data.get("signals") or [])[:3]]
        contradiction = data.get("contradiction")
        if not isinstance(contradiction, dict) or not contradiction.get("new_claim"):
            contradiction = None

        return {
            "frustration_score": score,
            "sentiment_label": label,
            "signals": signals or ["Customer message"],
            "contradiction": contradiction,
        }

