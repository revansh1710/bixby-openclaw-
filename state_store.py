"""SQLite state store tracking architecture sessions and Notion page mappings."""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def slugify_project(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\s-]", "", text.lower()).strip()
    cleaned = re.sub(r"[\s_-]+", "-", cleaned)
    return cleaned[:64] or "architecture-spec"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class ArchitectureRecord:
    project_key: str
    title: str
    version: int
    notion_page_id: str | None
    notion_url: str | None
    components: list[str]
    mermaid_code: str
    audit_findings: list[dict[str, Any]]
    sources: list[dict[str, str]]
    prompt_history: list[str]
    updated_at: str


class StateStore:
    """Persists session state so follow-up voice commands update existing Notion pages."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS architectures (
                    project_key TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1,
                    notion_page_id TEXT,
                    notion_url TEXT,
                    components_json TEXT NOT NULL,
                    mermaid_code TEXT NOT NULL,
                    audit_findings_json TEXT NOT NULL,
                    sources_json TEXT NOT NULL,
                    prompt_history_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS run_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_key TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    detail TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def get(self, project_key: str) -> ArchitectureRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM architectures WHERE project_key = ?",
                (project_key,),
            ).fetchone()
        if not row:
            return None
        return ArchitectureRecord(
            project_key=row["project_key"],
            title=row["title"],
            version=row["version"],
            notion_page_id=row["notion_page_id"],
            notion_url=row["notion_url"],
            components=json.loads(row["components_json"]),
            mermaid_code=row["mermaid_code"],
            audit_findings=json.loads(row["audit_findings_json"]),
            sources=json.loads(row["sources_json"]),
            prompt_history=json.loads(row["prompt_history_json"]),
            updated_at=row["updated_at"],
        )

    def get_latest(self) -> ArchitectureRecord | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM architectures ORDER BY updated_at DESC LIMIT 1"
            ).fetchone()
        if not row:
            return None
        return self.get(row["project_key"])

    def upsert(self, record: ArchitectureRecord) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO architectures (
                    project_key, title, version, notion_page_id, notion_url,
                    components_json, mermaid_code, audit_findings_json,
                    sources_json, prompt_history_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_key) DO UPDATE SET
                    title = excluded.title,
                    version = excluded.version,
                    notion_page_id = excluded.notion_page_id,
                    notion_url = excluded.notion_url,
                    components_json = excluded.components_json,
                    mermaid_code = excluded.mermaid_code,
                    audit_findings_json = excluded.audit_findings_json,
                    sources_json = excluded.sources_json,
                    prompt_history_json = excluded.prompt_history_json,
                    updated_at = excluded.updated_at
                """,
                (
                    record.project_key,
                    record.title,
                    record.version,
                    record.notion_page_id,
                    record.notion_url,
                    json.dumps(record.components),
                    record.mermaid_code,
                    json.dumps(record.audit_findings),
                    json.dumps(record.sources),
                    json.dumps(record.prompt_history),
                    record.updated_at,
                ),
            )

    def log_event(self, project_key: str, event_type: str, detail: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO run_events (project_key, event_type, detail, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (project_key, event_type, detail, utc_now_iso()),
            )
