"""FastAPI webhook server for Samsung Galaxy Bixby (Modes & Routines) -> OpenClaw -> Notion."""

from __future__ import annotations

import hmac
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

from config import Settings, load_settings
from orchestrator import GuardrailViolationError, OpenClawOrchestrator
from skills.guardrails import SlidingWindowRateLimiter
from state_store import StateStore, slugify_project

app = FastAPI(
    title="Bixby → OpenClaw → Notion Architecture Agent",
    version="1.1.0",
    description=(
        "Guardrail-protected voice-triggered architecture research, OWASP/IAM security auditing, "
        "dual Mermaid diagram generation, and stateful Notion publishing."
    ),
)

_settings: Settings = load_settings()
_store = StateStore(_settings.state_db_path)
_orchestrator = OpenClawOrchestrator(_settings, _store)
_rate_limiter = SlidingWindowRateLimiter(max_requests=20, window_seconds=60)


class BixbyWebhookPayload(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=2000, description="Voice command transcribed by Bixby.")
    project_key: Optional[str] = Field(
        default=None,
        description="Optional stable project slug; reusing it updates the existing Notion page.",
    )
    update_latest: bool = Field(
        default=False,
        description="If true and project_key is omitted, patches the most recent spec.",
    )
    title: Optional[str] = Field(default=None, description="Optional custom page title.")


def verify_webhook_secret(authorization: Optional[str] = Header(default=None)) -> None:
    expected = _settings.webhook_secret
    if not expected:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer webhook secret")
    supplied = authorization.removeprefix("Bearer ").strip()
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=403, detail="Invalid webhook secret")


def enforce_rate_limit(request: Request) -> None:
    client_ip = request.client.host if request.client else "unknown"
    if not _rate_limiter.allow(client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again in a minute.")


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "version": "1.1.0",
        "demo_mode": _settings.demo_mode,
        "notion_enabled": _settings.notion_enabled,
        "gemini_enabled": _settings.gemini_enabled,
    }


@app.post(
    "/webhook/bixby",
    dependencies=[Depends(verify_webhook_secret), Depends(enforce_rate_limit)],
)
def bixby_webhook(payload: BixbyWebhookPayload) -> dict[str, object]:
    try:
        result = _orchestrator.run(
            prompt=payload.prompt,
            project_key=payload.project_key,
            update_latest=payload.update_latest,
            title_override=payload.title,
        )
    except GuardrailViolationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.to_dict()


@app.get("/specs/{project_key}")
def get_spec(project_key: str) -> dict[str, object]:
    record = _store.get(slugify_project(project_key))
    if not record:
        raise HTTPException(status_code=404, detail="Spec not found")
    return {
        "project_key": record.project_key,
        "title": record.title,
        "version": record.version,
        "notion_page_id": record.notion_page_id,
        "notion_url": record.notion_url,
        "components": record.components,
        "audit_findings": record.audit_findings,
        "sources": record.sources,
        "prompt_history": record.prompt_history,
        "updated_at": record.updated_at,
    }
