"""Official documentation researcher skill for OpenClaw.

Fetches authoritative references using Tavily (if configured), otherwise falls back
to a curated official documentation index matched against detected technologies.
"""

from __future__ import annotations

import re
from typing import Any

try:
    import httpx
except ImportError:  # pragma: no cover - allows dry-run without extra deps
    httpx = None  # type: ignore[assignment]


OFFICIAL_DOCS: dict[str, dict[str, str]] = {
    "aws": {
        "title": "AWS Well-Architected Framework",
        "url": "https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html",
        "summary": "Cloud reliability, security, and operational excellence best practices.",
    },
    "sqs": {
        "title": "Amazon SQS Developer Guide",
        "url": "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/welcome.html",
        "summary": "Standard/FIFO queues, dead-letter queues, visibility timeouts, and KMS encryption.",
    },
    "gcp": {
        "title": "Google Cloud Architecture Framework",
        "url": "https://cloud.google.com/architecture/framework",
        "summary": "Security, reliability, cost, and performance design guidance on GCP.",
    },
    "cloud run": {
        "title": "Google Cloud Run Documentation",
        "url": "https://cloud.google.com/run/docs",
        "summary": "Managed container execution with IAM, Secret Manager, and VPC egress controls.",
    },
    "postgres": {
        "title": "PostgreSQL Documentation",
        "url": "https://www.postgresql.org/docs/current/",
        "summary": "ACID transactions, TLS connections, row-level security, and backup/PITR.",
    },
    "redis": {
        "title": "Redis Security & Caching Guide",
        "url": "https://redis.io/docs/latest/operate/oss_and_stack/management/security/",
        "summary": "ACLs, TLS in transit, protected mode, and eviction strategies for caching.",
    },
    "kafka": {
        "title": "Apache Kafka Security Docs",
        "url": "https://kafka.apache.org/documentation/#security",
        "summary": "SASL/mTLS authentication, ACL authorization, and encrypted transport.",
    },
    "webhook": {
        "title": "OWASP Webhook Security Cheat Sheet",
        "url": "https://cheatsheetseries.owasp.org/cheatsheets/Webhook_Security_Cheat_Sheet.html",
        "summary": "HMAC signature verification, timestamp replay defense, and idempotency keys.",
    },
    "payment": {
        "title": "PCI DSS Quick Reference Guide",
        "url": "https://www.pcisecuritystandards.org/document_library/",
        "summary": "Tokenization, network segmentation, least-privilege access, and audit logging.",
    },
    "fastapi": {
        "title": "FastAPI Security Documentation",
        "url": "https://fastapi.tiangolo.com/tutorial/security/",
        "summary": "OAuth2/JWT dependencies, strict Pydantic validation, and HTTPS deployment.",
    },
    "notion": {
        "title": "Notion API Reference",
        "url": "https://developers.notion.com/reference/intro",
        "summary": "Authenticated block and page APIs with rate-limit handling.",
    },
    "kubernetes": {
        "title": "Kubernetes Security Checklist",
        "url": "https://kubernetes.io/docs/concepts/security/security-checklist/",
        "summary": "RBAC, NetworkPolicies, Pod Security Standards, and secret encryption.",
    },
    "auth": {
        "title": "OWASP Authentication Cheat Sheet",
        "url": "https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html",
        "summary": "Strong token handling, MFA, rate limiting, and session lifecycle hygiene.",
    },
}

COMPONENT_KEYWORDS: list[tuple[str, str]] = [
    ("webhook", "Webhook Ingress"),
    ("api", "API Gateway"),
    ("payment", "Payment Service"),
    ("stripe", "Payment Provider"),
    ("sqs", "AWS SQS Queue"),
    ("kafka", "Kafka Event Bus"),
    ("queue", "Message Queue"),
    ("postgres", "PostgreSQL DB"),
    ("postgresql", "PostgreSQL DB"),
    ("mysql", "MySQL DB"),
    ("mongo", "MongoDB"),
    ("redis", "Redis Cache"),
    ("cache", "Cache Layer"),
    ("worker", "Async Worker"),
    ("cloud run", "Cloud Run Service"),
    ("lambda", "Serverless Function"),
    ("kubernetes", "Kubernetes Cluster"),
    ("notion", "Notion API"),
    ("bixby", "Samsung Bixby"),
    ("llm", "LLM Gateway"),
    ("gemini", "Gemini Model API"),
]


def extract_components(prompt: str, existing: list[str] | None = None) -> list[str]:
    """Deterministically extracts architecture components from a voice prompt."""
    lower = prompt.lower()
    components: list[str] = list(existing or [])
    for keyword, label in COMPONENT_KEYWORDS:
        if re.search(rf"\b{re.escape(keyword)}\b", lower) and label not in components:
            components.append(label)
    if not components:
        components.extend(["Client App", "Backend Service", "Primary Database"])
    return components


def clean_source_summary(text: str, max_length: int = 200) -> str:
    """Strips raw Markdown headings, formatting glyphs, and trailing citation digits for Notion."""
    if not text:
        return ""
    # Replace markdown links [label](url) -> label
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Remove heading markers (#, ##, ###), bullets, and decorative glyphs per line
    lines: list[str] = []
    for raw_line in cleaned.splitlines():
        line = raw_line.strip()
        line = re.sub(r"^#{1,6}\s+", "", line)
        line = re.sub(r"^[-*•🔹◽]\s+", "", line)
        line = line.replace("`", "").replace("**", "").replace("__", "")
        line = re.sub(r"[\*_]{1,2}([^\*_]+)[\*_]{1,2}", r"\1", line)
        # Drop stray trailing citation digits (e.g., "Cheat Sheet1" -> "Cheat Sheet")
        line = re.sub(r"(?<=[A-Za-z])\d{1,2}(?=\s|$|[,.;:])", "", line)
        line = line.strip(" :|-")
        if line and line.lower() not in {"stay organized with collections", "things you need to know"}:
            lines.append(line)
    joined = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if len(joined) <= max_length:
        return joined
    clipped = joined[:max_length].rsplit(" ", 1)[0].rstrip(",;:-")
    return f"{clipped}..."


def research_official_docs(
    prompt: str,
    components: list[str],
    tavily_api_key: str = "",
    demo_mode: bool = True,
) -> list[dict[str, str]]:
    """Returns cited official documentation references for the requested stack."""
    sources: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    if tavily_api_key and not demo_mode and httpx is not None:
        query = f"official documentation security best practices {prompt}"
        official_domains = [
            "docs.aws.amazon.com",
            "cloud.google.com",
            "cheatsheetseries.owasp.org",
            "owasp.org",
            "www.postgresql.org",
            "redis.io",
            "kafka.apache.org",
            "kubernetes.io",
            "fastapi.tiangolo.com",
            "developers.notion.com",
            "www.pcisecuritystandards.org",
        ]
        try:
            resp = httpx.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": tavily_api_key,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": 5,
                    "include_domains": official_domains,
                },
                timeout=12.0,
            )
            resp.raise_for_status()
            for item in resp.json().get("results", []):
                url = str(item.get("url", "")).strip()
                if url and url not in seen_urls:
                    seen_urls.add(url)
                    sources.append(
                        {
                            "title": clean_source_summary(str(item.get("title", "Official Reference")), max_length=120),
                            "url": url,
                            "summary": clean_source_summary(str(item.get("content", "")), max_length=200),
                        }
                    )
        except Exception:
            # Fall through to curated official docs registry so the pipeline stays reliable.
            pass

    haystack = f"{prompt} {' '.join(components)}".lower()
    for key, doc in OFFICIAL_DOCS.items():
        if key in haystack and doc["url"] not in seen_urls:
            seen_urls.add(doc["url"])
            sources.append(dict(doc))

    # Always include baseline OWASP + Cloud Architecture guidance.
    baseline_keys = ("auth", "aws")
    for key in baseline_keys:
        doc = OFFICIAL_DOCS[key]
        if doc["url"] not in seen_urls:
            seen_urls.add(doc["url"])
            sources.append(dict(doc))

    return sources[:6]


def summarize_research(prompt: str, components: list[str], sources: list[dict[str, str]]) -> dict[str, Any]:
    """Bundles extracted components and cited official references."""
    return {
        "prompt": prompt,
        "components": components,
        "sources": sources,
        "source_count": len(sources),
    }
