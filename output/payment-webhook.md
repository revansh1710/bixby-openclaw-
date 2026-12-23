# Webhook-driven payment service using AWS SQS and Postgres (v2)

> **Executive Summary:** Revision v2 specifies 11 components for 'Add Redis caching and re-audit'. OpenClaw caught 1 security/resilience gap(s) and automatically hardened the diagrams before publishing.

- **Project Key:** `payment-webhook`
- **Updated At:** `2026-12-23T05:33:19+00:00`
- **Components (11):** Webhook Ingress, Payment Service, AWS SQS Queue, PostgreSQL DB, API Gateway + Auth/Rate Limit, HMAC Verifier & Idempotency Guard, Secret Manager + Least-Privilege IAM, Dead-Letter Queue (DLQ), Audit Logs & Metrics, Redis Cache, Redis TLS/ACL Policy

## Audited System Architecture (Mermaid.js)

```mermaid
flowchart LR
    subgraph TitleBox["Webhook-driven payment service using AWS SQS and Postgres"]
        subgraph Edge["Edge and Ingress"]
            N1["Webhook Ingress"]
            N5["API Gateway + Auth/Rate Limit"]
        end
        subgraph Core["Core Orchestration"]
            N2["Payment Service"]
        end
        subgraph Data["State, Queue and Data"]
            N3["AWS SQS Queue"]
            N4["PostgreSQL DB"]
            N10["Redis Cache"]
        end
        subgraph Sec["Security and Audit Controls"]
            N6["HMAC Verifier & Idempotency Guard"]
            N7["Secret Manager + Least-Privilege IAM"]
            N8["Dead-Letter Queue (DLQ)"]
            N9["Audit Logs & Metrics"]
            N11["Redis TLS/ACL Policy"]
        end
    end
    N1 --> N5
    N5 --> N2
    N2 --> N3
    N3 --> N4
    N4 --> N10
    N6 -.-> N2
    N7 -.-> N2
    N8 -.-> N2
    N9 -.-> N2
    N11 -.-> N2
```

## Request & Security Flow (Sequence Diagram)

```mermaid
sequenceDiagram
    autonumber
    participant Client as Client / Caller
    participant Edge as API Gateway & Auth
    participant Svc as Core Service
    participant Cache as Redis Cache
    participant Queue as Async Queue / Bus
    participant DB as Primary Database
    participant Audit as Audit Logs & IAM
    Client->>+Edge: HTTPS Request (signed)
    Edge->>Audit: Verify token, HMAC & rate limit
    Edge->>+Svc: Forward validated request
    Svc->>Cache: Lookup (TLS + ACL)
    Cache-->>Svc: Hit or Miss
    Svc->>Queue: Publish event (with DLQ)
    Svc->>DB: Transactional read/write (TLS)
    DB-->>Svc: Commit ACK
    Svc->>Audit: Emit structured audit log
    Svc-->>-Edge: 200 OK / Accepted
    Edge-->>-Client: JSON Response
```

## Security & Best-Practice Audit

- **[MEDIUM] SEC-005 — Cache Transport Security & Eviction Policy Unspecified** (`AUTO_REMEDIATED`): Require TLS in transit, disable default anonymous access via ACLs, and set explicit TTLs to prevent stale or unbounded memory usage. *(Added: `Redis TLS/ACL Policy`)*

## Key Architecture Tradeoffs

- Async decoupling improves fault isolation and spike handling at the cost of eventual consistency.
- In-memory caching reduces database read latency, requiring explicit TTL and cache-invalidation rules.
- Relational storage provides ACID guarantees; read replicas or partitioning may be needed at high write scale.

## Non-Functional Requirements & Operations

- Availability: Deploy stateless compute across multiple zones with health checks and automated retries.
- Security: Enforce TLS 1.2+ in transit, encryption at rest via KMS, and least-privilege IAM roles.
- Observability: Correlate every request with a trace ID across structured logs, latency metrics, and error budgets.
- Compliance: Use idempotency keys, HMAC signature verification, and avoid storing raw PCI/PAN data.

## Guardrails Applied

- Input checks passed: length_check, secret_pii_redaction, prompt_injection_check, topic_relevance_check
- Citation safety: 6 HTTPS official link(s) verified (0 dropped)

## Official Documentation References

- [AWS Well-Architected Framework](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html) — Cloud reliability, security, and operational excellence best practices.
- [Amazon SQS Developer Guide](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/welcome.html) — Standard/FIFO queues, dead-letter queues, visibility timeouts, and KMS encryption.
- [PostgreSQL Documentation](https://www.postgresql.org/docs/current/) — ACID transactions, TLS connections, row-level security, and backup/PITR.
- [Redis Security & Caching Guide](https://redis.io/docs/latest/operate/oss_and_stack/management/security/) — ACLs, TLS in transit, protected mode, and eviction strategies for caching.
- [OWASP Webhook Security Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Webhook_Security_Cheat_Sheet.html) — HMAC signature verification, timestamp replay defense, and idempotency keys.
- [PCI DSS Quick Reference Guide](https://www.pcisecuritystandards.org/document_library/) — Tokenization, network segmentation, least-privilege access, and audit logging.

## Voice Revision History

1. **v1:** Design a webhook-driven payment service using AWS SQS and Postgres
2. **v2:** Add Redis caching and re-audit
