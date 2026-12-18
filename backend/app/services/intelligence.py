"""Intelligence layer: Fix Confidence decay, Frustration Radar, Pre-Call Briefing, and Constellation."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from app.schemas import (
    ConstellationEdge,
    ConstellationNode,
    ConstellationOut,
    FixConfidenceItem,
    FrustrationRadarOut,
    FrustrationSnapshotOut,
    PreCallBriefingOut,
)
from app.services.hindsight_service import HindsightService

BRIEFING_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "who_they_are": {"type": "string"},
        "recurring_issues": {"type": "array", "items": {"type": "string"}},
        "what_works": {"type": "array", "items": {"type": "string"}},
        "what_to_avoid": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["who_they_are", "recurring_issues", "what_works", "what_to_avoid"],
}


def _parse_iso(ts: str) -> datetime:
    cleaned = ts.replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def compute_fix_confidence(
    outcome_rows: list[dict[str, Any]],
    now: datetime | None = None,
    half_life_days: float = 21.0,
) -> list[FixConfidenceItem]:
    """Compute exponentially time-decayed success rate for each solution."""
    ref_now = now or datetime.now(timezone.utc)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in outcome_rows:
        grouped[row["solution_key"]].append(row)

    results: list[FixConfidenceItem] = []
    for sol_key, rows in grouped.items():
        rows_sorted = sorted(rows, key=lambda r: r["created_at"])
        total_weight = 0.0
        worked_weight = 0.0
        worked_cnt = 0
        failed_cnt = 0

        for row in rows_sorted:
            age_days = max(0.0, (ref_now - _parse_iso(row["created_at"])).total_seconds() / 86400.0)
            weight = math.exp(-math.log(2) * age_days / half_life_days)
            total_weight += weight
            if row["outcome"] == "worked":
                worked_weight += weight
                worked_cnt += 1
            else:
                failed_cnt += 1

        pct = round((100.0 * worked_weight / total_weight) if total_weight > 0 else 0.0, 1)
        recommendation = "proven" if pct >= 70.0 else "mixed" if pct >= 40.0 else "avoid"
        latest = rows_sorted[-1]

        results.append(
            FixConfidenceItem(
                solution_key=sol_key,
                solution_label=latest["solution_label"],
                confidence_pct=pct,
                worked_count=worked_cnt,
                failed_count=failed_cnt,
                last_outcome=latest["outcome"],
                last_used_at=latest["created_at"],
                recommendation=recommendation,
            )
        )

    results.sort(key=lambda item: (item.confidence_pct, item.worked_count), reverse=True)
    return results


def compute_frustration_radar(snapshot_rows: list[dict[str, Any]]) -> FrustrationRadarOut:
    """Compute cross-visit frustration trend and churn risk warning."""
    if not snapshot_rows:
        return FrustrationRadarOut(
            current_score=0,
            sentiment_label="calm",
            at_risk=False,
            trend_delta=0,
            history=[],
        )

    ordered = sorted(snapshot_rows, key=lambda r: r["created_at"])
    history = [
        FrustrationSnapshotOut(
            id=r["id"],
            score=int(r["score"]),
            sentiment_label=r["sentiment_label"],
            signals=json.loads(r["signals_json"] or "[]"),
            created_at=r["created_at"],
        )
        for r in ordered
    ]

    latest = history[-1]
    prev = history[-2] if len(history) >= 2 else latest
    first = history[0]
    trend_delta = latest.score - prev.score
    overall_rise = latest.score - first.score
    at_risk = latest.score >= 70 or (latest.score >= 55 and overall_rise >= 25)

    return FrustrationRadarOut(
        current_score=latest.score,
        sentiment_label=latest.sentiment_label,
        at_risk=at_risk,
        trend_delta=trend_delta,
        history=history,
    )


async def build_pre_call_briefing(
    customer: dict[str, Any],
    fix_items: list[FixConfidenceItem],
    tickets: list[dict[str, Any]],
    hindsight: HindsightService,
) -> PreCallBriefingOut:
    """Generate a 10-second Pre-Call Briefing using Hindsight reflect (with clean fallback)."""
    if customer.get("memory_wiped_at"):
        memories, listed_ok = await hindsight.list_memories(customer["bank_id"], limit=5)
        if not listed_ok or len(memories) == 0:
            return PreCallBriefingOut(
                who_they_are=f"{customer['name']} ({customer['company']}, {customer['plan']} plan) — memory bank was cleared.",
                recurring_issues=[],
                what_works=[],
                what_to_avoid=[],
                source="empty",
            )

    query = (
        f"Prepare a 10-second support agent pre-call briefing for {customer['name']} "
        f"at {customer['company']}. Summarize: (1) who_they_are including style/preferences, "
        "(2) recurring_issues, (3) what_works, and (4) what_to_avoid."
    )
    text, structured, ok = await hindsight.reflect(
        bank_id=customer["bank_id"],
        query=query,
        budget="low",
        response_schema=BRIEFING_JSON_SCHEMA,
    )
    if ok and isinstance(structured, dict) and structured.get("who_they_are"):
        return PreCallBriefingOut(
            who_they_are=str(structured.get("who_they_are", "")),
            recurring_issues=[str(x) for x in (structured.get("recurring_issues") or [])[:4]],
            what_works=[str(x) for x in (structured.get("what_works") or [])[:4]],
            what_to_avoid=[str(x) for x in (structured.get("what_to_avoid") or [])[:4]],
            source="hindsight_reflect",
        )
    if ok and text:
        return PreCallBriefingOut(
            who_they_are=text.strip(),
            recurring_issues=[t["subject"] for t in tickets[:3]],
            what_works=[f"{f.solution_label} ({f.confidence_pct}%)" for f in fix_items if f.recommendation == "proven"][:3],
            what_to_avoid=[f"{f.solution_label} ({f.confidence_pct}%)" for f in fix_items if f.recommendation == "avoid"][:3],
            source="hindsight_reflect",
        )

    prefs = json.loads(customer.get("preferences_json") or "{}")
    style = prefs.get("communication_style", "Standard support tone")
    stack = prefs.get("stack", "Unspecified stack")
    return PreCallBriefingOut(
        who_they_are=f"{customer['name']} ({customer['company']}, {customer['plan']} in {customer['location']}). Prefers: {style}. Stack: {stack}.",
        recurring_issues=[t["subject"] for t in tickets[:3]],
        what_works=[
            f"{f.solution_label} ({f.confidence_pct}% confidence)"
            for f in fix_items
            if f.recommendation in ("proven", "mixed")
        ][:3],
        what_to_avoid=[
            f"{f.solution_label} (failed {f.failed_count}x, {f.confidence_pct}%)"
            for f in fix_items
            if f.recommendation == "avoid"
        ][:3],
        source="sqlite_fallback",
    )


def _classify_memory_category(text: str, tags: list[str]) -> str:
    lower = text.lower()
    tag_set = {t.lower() for t in tags}
    if "failed" in tag_set or "failed" in lower:
        return "fix_failed"
    if "worked" in tag_set or "worked" in lower or "resolved" in lower:
        return "fix_worked"
    if "preference" in tag_set or "prefers" in lower or "hates" in lower or "likes" in lower:
        return "preference"
    if "profile" in tag_set or "plan" in lower or "based in" in lower:
        return "profile"
    return "issue"


def _short_label(text: str, max_len: int = 34) -> str:
    clean = " ".join(text.split())
    return clean if len(clean) <= max_len else clean[: max_len - 1].rstrip() + "…"


async def build_constellation(
    customer: dict[str, Any],
    fix_items: list[FixConfidenceItem],
    tickets: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    hindsight: HindsightService,
) -> ConstellationOut:
    """Build the Memory Constellation graph nodes and edges for a customer."""
    anchor = ConstellationNode(
        id="anchor-customer",
        label=customer["name"],
        full_text=f"{customer['name']} · {customer['company']} ({customer['plan']})",
        category="anchor",
    )

    if customer.get("memory_wiped_at"):
        memories, listed_ok = await hindsight.list_memories(customer["bank_id"], limit=50)
        if not listed_ok or len(memories) == 0:
            return ConstellationOut(
                customer_id=customer["id"],
                bank_id=customer["bank_id"],
                source="wiped",
                nodes=[anchor],
                edges=[],
            )

    memories, listed_ok = await hindsight.list_memories(customer["bank_id"], limit=40)
    confidence_lookup = {f.solution_label.lower(): f.confidence_pct for f in fix_items}

    nodes: list[ConstellationNode] = [anchor]
    edges: list[ConstellationEdge] = []
    source_mode: str = "hindsight"

    if listed_ok and memories:
        for mem in memories:
            cat = _classify_memory_category(mem.text, mem.tags)
            conf = None
            for label_lower, pct in confidence_lookup.items():
                if label_lower in mem.text.lower():
                    conf = pct
                    break
            nodes.append(
                ConstellationNode(
                    id=mem.id,
                    label=_short_label(mem.text),
                    full_text=mem.text,
                    category=cat,  # type: ignore[arg-type]
                    date=mem.date,
                    confidence_pct=conf,
                    entities=mem.entities,
                )
            )
            edges.append(ConstellationEdge(source="anchor-customer", target=mem.id, relation=cat))
    else:
        source_mode = "sqlite_fallback"
        prefs = json.loads(customer.get("preferences_json") or "{}")
        if prefs.get("communication_style"):
            nid = "pref-style"
            nodes.append(
                ConstellationNode(
                    id=nid,
                    label=_short_label(prefs["communication_style"]),
                    full_text=f"Style preference: {prefs['communication_style']}",
                    category="preference",
                    entities=["style"],
                )
            )
            edges.append(ConstellationEdge(source="anchor-customer", target=nid, relation="preference"))

        if prefs.get("stack"):
            nid = "profile-stack"
            nodes.append(
                ConstellationNode(
                    id=nid,
                    label=_short_label(prefs["stack"]),
                    full_text=f"Environment: {prefs['stack']}",
                    category="profile",
                    entities=["stack"],
                )
            )
            edges.append(ConstellationEdge(source="anchor-customer", target=nid, relation="profile"))

        for tkt in tickets[:4]:
            nid = f"issue-{tkt['id']}"
            nodes.append(
                ConstellationNode(
                    id=nid,
                    label=_short_label(tkt["subject"]),
                    full_text=f"Ticket ({tkt['status']}): {tkt['subject']}",
                    category="issue",
                    date=tkt["updated_at"],
                    entities=["ticket"],
                )
            )
            edges.append(ConstellationEdge(source="anchor-customer", target=nid, relation="issue"))

        for fix in fix_items[:6]:
            nid = f"fix-{fix.solution_key}"
            cat = "fix_failed" if fix.recommendation == "avoid" else "fix_worked"
            nodes.append(
                ConstellationNode(
                    id=nid,
                    label=_short_label(fix.solution_label),
                    full_text=f"{fix.solution_label} — {fix.confidence_pct}% confidence ({fix.worked_count}W/{fix.failed_count}F)",
                    category=cat,  # type: ignore[arg-type]
                    date=fix.last_used_at,
                    confidence_pct=fix.confidence_pct,
                    entities=["solution"],
                )
            )
            edges.append(ConstellationEdge(source="anchor-customer", target=nid, relation=cat))

        for msg in messages:
            if msg.get("role") == "agent" and msg.get("xray_spans_json"):
                for span in json.loads(msg["xray_spans_json"]):
                    mem_id = span.get("memory_id")
                    if mem_id and not any(n.id == mem_id for n in nodes):
                        nodes.append(
                            ConstellationNode(
                                id=mem_id,
                                label=_short_label(span.get("memory_text", span["phrase"])),
                                full_text=span.get("memory_text", span["phrase"]),
                                category="profile" if span.get("memory_type") == "world" else "fix_worked",
                                date=span.get("memory_date"),
                            )
                        )
                        edges.append(ConstellationEdge(source="anchor-customer", target=mem_id, relation="recalled"))

    # Add cross-links between non-anchor nodes sharing entities
    non_anchor = [n for n in nodes if n.id != "anchor-customer" and n.entities]
    for i, left in enumerate(non_anchor):
        left_ents = {e.lower() for e in left.entities}
        for right in non_anchor[i + 1 :]:
            if left_ents & {e.lower() for e in right.entities}:
                edges.append(ConstellationEdge(source=left.id, target=right.id, relation="shared_entity"))

    return ConstellationOut(
        customer_id=customer["id"],
        bank_id=customer["bank_id"],
        source=source_mode,  # type: ignore[arg-type]
        nodes=nodes,
        edges=edges,
    )
