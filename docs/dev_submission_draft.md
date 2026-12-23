*This is a submission for the [OpenClaw Challenge: Round 2](https://dev.to/challenges/openclaw-2026-12-16).*

<!-- Suggested Title:
I Spoke an Architecture Idea to Bixby. OpenClaw Caught 3+ Security Gaps Before It Hit Notion.
-->
<!-- Tags: #openclawchallenge #devchallenge #openclaw #notion -->

## What it does

I turn quick voice prompts on my **Samsung Galaxy** (via Bixby) into **official-doc-backed, security-audited, Mermaid-diagrammed architecture specs in Notion** — and follow-up voice commands update the **same** Notion page instead of creating messy duplicates.

When I say *"Design a webhook-driven payment service using AWS SQS and Postgres"*, OpenClaw doesn't just dump a chatbot answer: it pulls official docs, audits the design against OWASP/IAM/resilience checks, catches missing controls (HMAC verification, DLQ, Secret Manager/IAM, API Gateway rate limiting, audit logging), auto-hardens the Mermaid diagram, validates the syntax, and publishes the structured page to Notion.

When I follow up with *"Add Redis caching and re-audit"*, it loads the saved project state, increments to `v2`, adds Redis TLS/ACL guidance, regenerates and validates the diagram, and patches the existing Notion page in place.

## How it works

1. **Trigger Layer (Samsung Galaxy Bixby):**
   A Bixby voice command triggers a Samsung **Modes and Routines** webhook POST (secured with a Bearer token) to the OpenClaw FastAPI server (`/webhook/bixby`). An optional native Bixby Capsule snippet (`bixby/SendToOpenClaw.js`) is also included.
2. **Researcher Skill (`skills/researcher.py`):**
   Extracts components from the voice prompt and retrieves authoritative official documentation references (Tavily live search when configured, with curated official AWS/GCP/OWASP/PostgreSQL/Redis/SQS docs fallback).
3. **Security & Best-Practice Auditor (`skills/security_auditor.py`):**
   Evaluates the proposed architecture against OWASP, IAM, Zero-Trust, webhook signature/replay protection, DLQ resilience, cache TLS/ACL, and audit logging rules. Missing controls are flagged (`AUTO_REMEDIATED`) and injected into the architecture automatically.
4. **Self-Healing Diagram Synthesizer (`skills/diagram_generator.py`):**
   Builds a layered `flowchart LR` Mermaid.js diagram, validates headers/subgraphs/quotes/parentheses, and automatically repairs common syntax failures before publishing.
5. **Stateful Notion Publisher (`state_store.py` + `skills/notion_publisher.py`):**
   SQLite stores `project_key → notion_page_id`, version number, components, and prompt history. Follow-up voice commands update the existing Notion page in place with an Executive Summary callout, embedded Mermaid code block, security audit checklist, cited doc URLs, and revision history.

## Demo

<!-- Embed your 60–120 second demo video here!
Recommended shot list:
1. Speak Command 1 on Samsung Galaxy: "Design a webhook-driven payment service using AWS SQS and Postgres"
2. Show OpenClaw logs catching security gaps & validating Mermaid
3. Open Notion page v1 showing summary callout, Mermaid diagram, audit items & official doc links
4. Speak Command 2: "Add Redis caching and re-audit"
5. Refresh the SAME Notion page -> now v2 with Redis + TLS/ACL control added!
-->

*Demo video link: `<ADD_YOUR_VIDEO_LINK_HERE>`*

## Track

**Workshop Wonders** — turning on-the-go architecture ideas into production-minded, security-audited Notion specs with zero manual diagramming.

## Setup

Public repository: `<ADD_YOUR_GITHUB_REPO_URL>`

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

Quick dry-run (no API keys required):

```bash
python cli.py "Design a webhook-driven payment service using AWS SQS and Postgres" --project payment-webhook
python cli.py "Add Redis caching and re-audit" --update-latest
```

Run the webhook server for Samsung Bixby:

```bash
uvicorn server:app --host 0.0.0.0 --port 8080
```

See `bixby/modes_and_routines.md` for the Samsung Galaxy webhook configuration.

### Disclosures
- Model provider (optional): Google Gemini API (`gemini-2.5-flash`) via Google AI Studio; pipeline also runs deterministically in `DEMO_MODE=true`.
- Third-party APIs: Notion API (`notion-client`), optional Tavily Search API.
- No private keys, tokens, or personal data are committed or shown in the demo.

## Agent Session

<!-- Optional: paste your DEV Agent Session embed from https://dev.to/agent_sessions/new -->
