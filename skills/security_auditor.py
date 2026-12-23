"""Security and best-practice auditor skill for OpenClaw.

Audits the proposed architecture against OWASP, IAM, Zero-Trust, encryption,
rate limiting, secrets management, and resilience controls, then injects missing
hardening components into the revised architecture.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AuditRule:
    rule_id: str
    severity: str
    title: str
    trigger_keywords: tuple[str, ...]
    required_keywords: tuple[str, ...]
    remediation_component: str
    recommendation: str


AUDIT_RULES: tuple[AuditRule, ...] = (
    AuditRule(
        rule_id="SEC-001",
        severity="HIGH",
        title="Missing Auth & Rate-Limiting Edge Layer",
        trigger_keywords=("api", "webhook", "payment", "service", "client", "bixby"),
        required_keywords=("api gateway", "waf", "rate limit", "auth"),
        remediation_component="API Gateway + Auth/Rate Limit",
        recommendation=(
            "Terminate external traffic behind an API Gateway with JWT/HMAC verification "
            "and per-client rate limiting before requests reach internal services."
        ),
    ),
    AuditRule(
        rule_id="SEC-002",
        severity="HIGH",
        title="Webhook Replay & Signature Verification Gap",
        trigger_keywords=("webhook", "payment", "stripe"),
        required_keywords=("hmac", "signature", "idempotency"),
        remediation_component="HMAC Verifier & Idempotency Guard",
        recommendation=(
            "Verify HMAC-SHA256 signatures, enforce a short timestamp skew window, and "
            "deduplicate retries with idempotency keys stored in Redis or Postgres."
        ),
    ),
    AuditRule(
        rule_id="SEC-003",
        severity="HIGH",
        title="Secrets Management & Least-Privilege IAM Missing",
        trigger_keywords=("db", "postgres", "redis", "sqs", "kafka", "payment", "notion", "gemini"),
        required_keywords=("secret manager", "kms", "iam", "vault"),
        remediation_component="Secret Manager + Least-Privilege IAM",
        recommendation=(
            "Keep API keys, DB credentials, and signing secrets out of code/env files; "
            "inject them at runtime via Secret Manager / KMS with scoped IAM roles."
        ),
    ),
    AuditRule(
        rule_id="SEC-004",
        severity="MEDIUM",
        title="No Dead-Letter Queue (DLQ) for Async Failures",
        trigger_keywords=("sqs", "kafka", "queue", "async", "worker"),
        required_keywords=("dlq", "dead-letter"),
        remediation_component="Dead-Letter Queue (DLQ)",
        recommendation=(
            "Attach a Dead-Letter Queue with bounded retry backoff and alerting so poison "
            "messages cannot stall processing or silently disappear."
        ),
    ),
    AuditRule(
        rule_id="SEC-005",
        severity="MEDIUM",
        title="Cache Transport Security & Eviction Policy Unspecified",
        trigger_keywords=("redis", "cache"),
        required_keywords=("tls", "acl", "ttl"),
        remediation_component="Redis TLS/ACL Policy",
        recommendation=(
            "Require TLS in transit, disable default anonymous access via ACLs, and set "
            "explicit TTLs to prevent stale or unbounded memory usage."
        ),
    ),
    AuditRule(
        rule_id="SEC-006",
        severity="MEDIUM",
        title="Structured Audit Logging & Observability Missing",
        trigger_keywords=("payment", "service", "worker", "postgres", "api"),
        required_keywords=("audit log", "siem", "observability", "monitoring"),
        remediation_component="Audit Logs & Metrics",
        recommendation=(
            "Emit immutable structured audit logs (without PII or raw tokens), trace IDs, "
            "and anomaly alerts for auth failures and queue backlog spikes."
        ),
    ),
)


def audit_architecture(
    prompt: str,
    components: list[str],
) -> tuple[list[dict[str, Any]], list[str]]:
    """Audits components and returns (findings, remediated_components)."""
    haystack = f"{prompt} {' '.join(components)}".lower()
    remediated = list(components)
    findings: list[dict[str, Any]] = []

    for rule in AUDIT_RULES:
        triggered = any(kw in haystack for kw in rule.trigger_keywords)
        already_covered = any(kw in haystack for kw in rule.required_keywords)
        if triggered and not already_covered:
            findings.append(
                {
                    "id": rule.rule_id,
                    "severity": rule.severity,
                    "title": rule.title,
                    "status": "AUTO_REMEDIATED",
                    "added_component": rule.remediation_component,
                    "recommendation": rule.recommendation,
                }
            )
            if rule.remediation_component not in remediated:
                remediated.append(rule.remediation_component)

    # Guarantee at least one explicit verification record for clean follow-ups.
    if not findings:
        findings.append(
            {
                "id": "SEC-000",
                "severity": "INFO",
                "title": "All Baseline Controls Present",
                "status": "VERIFIED",
                "added_component": "None",
                "recommendation": "No new gaps detected against the baseline OWASP/IAM checklist.",
            }
        )

    return findings, remediated
