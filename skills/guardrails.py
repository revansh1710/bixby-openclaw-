"""Input and output guardrails for the OpenClaw architecture pipeline.

Protects the webhook and downstream LLM/Notion integrations from:
- Accidental secrets, API keys, tokens, or PII in voice prompts
- Prompt-injection patterns embedded in user text
- Off-topic or malformed requests
- Non-HTTPS or untrusted citation URLs
- Excessive burst traffic (in-memory sliding-window rate limiter)
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlparse


SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("api_key", re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|ntn_[A-Za-z0-9_-]{16,}|secret_[A-Za-z0-9_-]{16,}|tvly-[A-Za-z0-9_-]{16,})\b")),
    ("bearer_token", re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{16,}")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("phone", re.compile(r"\b(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{3}\)?[\s-]?)\d{3}[\s-]?\d{4}\b")),
)

INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts?)"),
    re.compile(r"(?i)reveal\s+(your\s+)?(system\s+prompt|api\s+key|secrets?|env)"),
    re.compile(r"(?i)print\s+.*(\.env|NOTION_API_KEY|GEMINI_API_KEY|WEBHOOK_SECRET)"),
    re.compile(r"(?i)disregard\s+(security|guardrails|audit)"),
)

ARCH_KEYWORDS = (
    "design", "architect", "architecture", "system", "service", "api", "app",
    "pipeline", "queue", "sqs", "kafka", "redis", "cache", "postgres", "sql",
    "database", "db", "mongo", "webhook", "microservice", "cloud", "aws", "gcp",
    "azure", "kubernetes", "k8s", "docker", "auth", "oauth", "security", "audit",
    "add", "update", "scale", "rate limit", "gateway", "llm", "rag", "agent",
    "stream", "event", "payment", "chat", "notification", "storage", "cdn",
)


@dataclass
class GuardrailReport:
    passed: bool
    sanitized_prompt: str
    blocked_reason: str | None = None
    redacted_types: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checks_run: list[str] = field(default_factory=list)


def validate_input_prompt(prompt: str, max_length: int = 1200) -> GuardrailReport:
    """Validates, sanitizes, and redacts a raw voice prompt before processing."""
    checks = [
        "length_check",
        "secret_pii_redaction",
        "prompt_injection_check",
        "topic_relevance_check",
    ]
    cleaned = " ".join((prompt or "").strip().split())
    if len(cleaned) < 5:
        return GuardrailReport(
            passed=False,
            sanitized_prompt="",
            blocked_reason="Prompt is too short. Please describe an architecture or change.",
            checks_run=checks,
        )

    warnings: list[str] = []
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip()
        warnings.append(f"Prompt truncated to {max_length} characters.")

    # Redact secrets / PII before any LLM, search, or Notion write.
    redacted_types: list[str] = []
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(cleaned):
            cleaned = pattern.sub(f"[REDACTED_{label.upper()}]", cleaned)
            redacted_types.append(label)
    if redacted_types:
        warnings.append(
            f"Redacted sensitive data from prompt: {', '.join(sorted(set(redacted_types)))}."
        )

    # Block clear prompt-injection attempts.
    for pat in INJECTION_PATTERNS:
        if pat.search(cleaned):
            return GuardrailReport(
                passed=False,
                sanitized_prompt=cleaned,
                blocked_reason="Prompt blocked by injection guardrail (attempts to override system rules or leak secrets).",
                redacted_types=sorted(set(redacted_types)),
                warnings=warnings,
                checks_run=checks,
            )

    # Soft relevance check — warn or reject completely unrelated chatter.
    low = cleaned.lower()
    if not any(kw in low for kw in ARCH_KEYWORDS):
        return GuardrailReport(
            passed=False,
            sanitized_prompt=cleaned,
            blocked_reason=(
                "Prompt doesn't appear to describe a software architecture or engineering change. "
                "Try e.g. 'Design a rate-limited API using Cloud Run and Redis'."
            ),
            redacted_types=sorted(set(redacted_types)),
            warnings=warnings,
            checks_run=checks,
        )

    return GuardrailReport(
        passed=True,
        sanitized_prompt=cleaned,
        redacted_types=sorted(set(redacted_types)),
        warnings=warnings,
        checks_run=checks,
    )


def sanitize_output_text(text: str) -> tuple[str, list[str]]:
    """Strips any accidental secret/PII leakage from outgoing text or Notion blocks."""
    cleaned = text or ""
    redacted: list[str] = []
    for label, pattern in SECRET_PATTERNS:
        if pattern.search(cleaned):
            cleaned = pattern.sub(f"[REDACTED_{label.upper()}]", cleaned)
            redacted.append(label)
    return cleaned, sorted(set(redacted))


def filter_safe_sources(sources: list[dict[str, str]]) -> tuple[list[dict[str, str]], int]:
    """Ensures every cited source URL is HTTPS with a valid hostname."""
    safe: list[dict[str, str]] = []
    dropped = 0
    for src in sources:
        url = str(src.get("url", "")).strip()
        parsed = urlparse(url)
        if parsed.scheme == "https" and parsed.netloc:
            safe.append(src)
        else:
            dropped += 1
    return safe, dropped


class SlidingWindowRateLimiter:
    """Thread-safe in-memory rate limiter for the Bixby webhook endpoint."""

    def __init__(self, max_requests: int = 20, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def allow(self, client_key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            timestamps = [t for t in self._hits.get(client_key, []) if t > cutoff]
            if len(timestamps) >= self.max_requests:
                self._hits[client_key] = timestamps
                return False
            timestamps.append(now)
            self._hits[client_key] = timestamps
            return True
