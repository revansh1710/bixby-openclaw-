"""Typed configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    demo_mode: bool
    state_db_path: Path
    log_level: str
    host: str
    port: int
    webhook_secret: str
    gemini_api_key: str
    gemini_model: str
    tavily_api_key: str
    notion_api_key: str
    notion_parent_page_id: str

    @property
    def notion_enabled(self) -> bool:
        return bool(self.notion_api_key and self.notion_parent_page_id and not self.demo_mode)

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.gemini_api_key and not self.demo_mode)


def load_settings() -> Settings:
    db_path = Path(os.getenv("STATE_DB_PATH", "data/openclaw_state.db"))
    return Settings(
        demo_mode=_as_bool(os.getenv("DEMO_MODE"), default=True),
        state_db_path=db_path,
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8080")),
        webhook_secret=os.getenv("WEBHOOK_SECRET", ""),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        tavily_api_key=os.getenv("TAVILY_API_KEY", ""),
        notion_api_key=os.getenv("NOTION_API_KEY", ""),
        notion_parent_page_id=os.getenv("NOTION_PARENT_PAGE_ID", ""),
    )
