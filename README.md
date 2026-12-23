# Bixby → OpenClaw → Notion Architecture Agent

> Built for **OpenClaw Challenge: Round 2** (*Workshop Wonders* track).

Turn a voice prompt on your **Samsung Galaxy (Bixby)** into an **official-doc-cited, security-audited, Mermaid-diagrammed Notion spec** — and update the **same** Notion page with follow-up voice commands.

## Architecture

```mermaid
flowchart LR
    Bixby["Samsung Galaxy Bixby"] --> Webhook["FastAPI /webhook/bixby"]
    Webhook --> Orch["OpenClawOrchestrator"]
    Orch --> State["SQLite StateStore"]
    Orch --> Res["skills/researcher.py"]
    Orch --> Aud["skills/security_auditor.py"]
    Orch --> Diag["skills/diagram_generator.py"]
    Diag --> Pub["skills/notion_publisher.py"]
    Pub --> Notion["Notion Page (create or update vN)"]
```

## Project Layout

- `config.py` — Typed environment configuration (`.env.example` template included)
- `state_store.py` — SQLite mapping of `project_key → notion_page_id`, versions, and audit history
- `orchestrator.py` — Closed-loop pipeline coordinating research, audit, Mermaid self-healing, and publishing
- `server.py` — FastAPI webhook server (`POST /webhook/bixby`, `GET /health`, `GET /specs/{project_key}`)
- `cli.py` — Local CLI for quick testing and demo recording
- `skills/researcher.py` — Official documentation citation fetcher (Tavily optional + curated official docs)
- `skills/security_auditor.py` — OWASP/IAM/Zero-Trust/DLQ/TLS audit & auto-remediation
- `skills/diagram_generator.py` — Mermaid.js synthesizer, validator, and self-healing repair loop
- `skills/notion_publisher.py` — Notion API publisher (creates and updates pages in place; writes Markdown preview in `DEMO_MODE=true`)
- `bixby/modes_and_routines.md` — Samsung Galaxy no-code webhook setup guide
- `bixby/SendToOpenClaw.js` — Optional native Bixby Capsule JS action
- `tests/test_pipeline.py` — Automated unit & integration tests
- `docs/dev_submission_draft.md` — Draft DEV.to submission using the official Round 2 template

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
```

### Run the 2-step stateful demo (works immediately in `DEMO_MODE=true`)

```bash
# Step 1: Create v1 (catches missing security controls & generates Mermaid)
python cli.py "Design a webhook-driven payment service using AWS SQS and Postgres" --project payment-webhook

# Step 2: Update the SAME spec to v2
python cli.py "Add Redis caching and re-audit" --update-latest
```

Inspect the rendered Markdown mirror at `output/payment-webhook.md`.

### Run with Live Notion + Gemini

Set these in `.env`:
- `DEMO_MODE=false`
- `NOTION_API_KEY` & `NOTION_PARENT_PAGE_ID`
- `GEMINI_API_KEY` (optional — enhances the executive summary)
- `TAVILY_API_KEY` (optional — live official doc web search)
- `WEBHOOK_SECRET` (strong random secret for Bixby Bearer auth)

Start the webhook server:

```bash
uvicorn server:app --host 0.0.0.0 --port 8080
```

Test it with `curl`:

```bash
curl -X POST http://localhost:8080/webhook/bixby \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer change-me-to-a-long-random-secret" \
  -d '{"prompt":"Design a webhook-driven payment service using AWS SQS and Postgres"}'
```

### Deploy on Google Cloud (Compute Engine VM)

1. Provision an Ubuntu 24.04 LTS `e2-small` VM and open HTTPS (443) or use Cloudflare Tunnel.
2. Clone the repo, create `.env`, install `requirements.txt`, and run `uvicorn server:app --host 0.0.0.0 --port 8080` inside `tmux` or a `systemd` service.
3. Point your Samsung Modes & Routines webhook (see `bixby/modes_and_routines.md`) at your HTTPS endpoint.

## Run Tests

```bash
pytest -v
```
