"""Structured Gemini-powered architecture planner with deterministic fallback.

Produces prompt-specific titles, executive summaries, key engineering tradeoffs,
non-functional considerations (scaling, reliability, cost, compliance), and
enriched component lists tailored to the user's exact voice request.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from config import Settings

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]


@dataclass
class ArchitecturePlan:
    title: str
    executive_summary: str
    components: list[str]
    key_tradeoffs: list[str] = field(default_factory=list)
    non_functional_notes: list[str] = field(default_factory=list)
    planner_source: str = "deterministic"  # "gemini" | "deterministic"


def _clean_title(prompt: str) -> str:
    trimmed = " ".join(prompt.strip().split())
    trimmed = re.sub(r"^(please\s+)?(design|build|architect|create)\s+(a|an)\s+", "", trimmed, flags=re.I)
    trimmed = trimmed.rstrip(".,!?")
    if not trimmed:
        return "System Architecture Spec"
    if len(trimmed) > 58:
        words = trimmed[:58].rsplit(" ", 1)[0]
        return words.rstrip(",;:")[:1].upper() + words.rstrip(",;:")[1:]
    return trimmed[0].upper() + trimmed[1:]


def _default_tradeoffs(components: list[str]) -> list[str]:
    low = " ".join(components).lower()
    tradeoffs: list[str] = []
    if "sqs" in low or "kafka" in low or "queue" in low:
        tradeoffs.append("Async decoupling improves fault isolation and spike handling at the cost of eventual consistency.")
    if "redis" in low or "cache" in low:
        tradeoffs.append("In-memory caching reduces database read latency, requiring explicit TTL and cache-invalidation rules.")
    if "postgres" in low or "sql" in low:
        tradeoffs.append("Relational storage provides ACID guarantees; read replicas or partitioning may be needed at high write scale.")
    if not tradeoffs:
        tradeoffs.append("Managed cloud services lower operational burden while trading off fine-grained infrastructure control.")
    return tradeoffs


def _default_nfr(components: list[str]) -> list[str]:
    low = " ".join(components).lower()
    notes = [
        "Availability: Deploy stateless compute across multiple zones with health checks and automated retries.",
        "Security: Enforce TLS 1.2+ in transit, encryption at rest via KMS, and least-privilege IAM roles.",
        "Observability: Correlate every request with a trace ID across structured logs, latency metrics, and error budgets.",
    ]
    if "payment" in low or "webhook" in low:
        notes.append("Compliance: Use idempotency keys, HMAC signature verification, and avoid storing raw PCI/PAN data.")
    return notes


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.S)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None


def plan_architecture(
    settings: Settings,
    prompt: str,
    extracted_components: list[str],
    findings: list[dict[str, Any]],
    version: int,
    existing_title: str | None = None,
) -> ArchitecturePlan:
    """Builds a structured ArchitecturePlan using Gemini when enabled, else deterministic defaults."""
    fallback_title = existing_title or _clean_title(prompt)
    remediated = [f for f in findings if f.get("status") == "AUTO_REMEDIATED"]
    fallback_summary = (
        f"Revision v{version} specifies {len(extracted_components)} components for "
        f"'{prompt}'. OpenClaw caught {len(remediated)} security/resilience gap(s) "
        f"and automatically hardened the diagrams before publishing."
        if remediated
        else f"Revision v{version} specifies {len(extracted_components)} components for "
        f"'{prompt}'. All baseline OWASP and IAM checks passed."
    )

    if not settings.gemini_enabled or httpx is None:
        return ArchitecturePlan(
            title=fallback_title,
            executive_summary=fallback_summary,
            components=list(extracted_components),
            key_tradeoffs=_default_tradeoffs(extracted_components),
            non_functional_notes=_default_nfr(extracted_components),
            planner_source="deterministic",
        )

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent?key={settings.gemini_api_key}"
    )
    instruction = (
        "You are a principal cloud & security architect. Return ONLY valid JSON (no markdown) with keys:\n"
        '{\n'
        '  "title": "concise 4-7 word architecture title",\n'
        '  "executive_summary": "2-3 crisp sentences explaining design + security hardening",\n'
        '  "components": ["short component names (max 8 new/core items)"],\n'
        '  "key_tradeoffs": ["3 concise bullet strings on real engineering tradeoffs"],\n'
        '  "non_functional_notes": ["3-4 concise strings covering scaling, reliability, cost, compliance"]\n'
        '}\n'
        f"User request: {prompt}\n"
        f"Existing components: {', '.join(extracted_components)}\n"
        f"Audit gaps auto-remediated: {len(remediated)}\n"
        f"Version: v{version}\n"
    )
    try:
        resp = httpx.post(
            url,
            json={
                "contents": [{"parts": [{"text": instruction}]}],
                "generationConfig": {"temperature": 0.2},
            },
            timeout=18.0,
        )
        resp.raise_for_status()
        candidates = resp.json().get("candidates", [])
        if candidates:
            raw_text = candidates[0]["content"]["parts"][0]["text"]
            parsed = _extract_json_object(raw_text)
            if parsed:
                merged_components = list(extracted_components)
                for item in parsed.get("components", [])[:8]:
                    name = str(item).strip()
                    if name and len(name) <= 42 and name not in merged_components:
                        merged_components.append(name)

                title = existing_title or str(parsed.get("title") or fallback_title).strip()[:70]
                summary = str(parsed.get("executive_summary") or fallback_summary).strip()
                tradeoffs = [str(t).strip() for t in parsed.get("key_tradeoffs", []) if str(t).strip()][:4]
                nfr = [str(n).strip() for n in parsed.get("non_functional_notes", []) if str(n).strip()][:5]

                return ArchitecturePlan(
                    title=title,
                    executive_summary=summary,
                    components=merged_components,
                    key_tradeoffs=tradeoffs or _default_tradeoffs(merged_components),
                    non_functional_notes=nfr or _default_nfr(merged_components),
                    planner_source="gemini",
                )
    except Exception:
        pass

    return ArchitecturePlan(
        title=fallback_title,
        executive_summary=fallback_summary,
        components=list(extracted_components),
        key_tradeoffs=_default_tradeoffs(extracted_components),
        non_functional_notes=_default_nfr(extracted_components),
        planner_source="deterministic",
    )
