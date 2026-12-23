"""Notion API publisher supporting both page creation and stateful in-place updates."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from state_store import ArchitectureRecord

try:
    from notion_client import Client as NotionClient
except ImportError:  # pragma: no cover - optional during local dry-run
    NotionClient = None  # type: ignore[assignment]


@dataclass
class PublishResult:
    mode: str  # "notion" | "local_preview"
    page_id: str | None
    url: str | None
    preview_path: str | None
    action: str  # "created" | "updated"


def _build_blocks(
    record: ArchitectureRecord,
    summary: str,
    sequence_mermaid: str = "",
    key_tradeoffs: list[str] | None = None,
    non_functional_notes: list[str] | None = None,
    guardrail_notes: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Constructs structured Notion blocks for an architecture spec."""
    blocks: list[dict[str, Any]] = [
        {
            "object": "block",
            "type": "callout",
            "callout": {
                "icon": {"type": "emoji", "emoji": "🛡️"},
                "rich_text": [
                    {
                        "type": "text",
                        "text": {
                            "content": (
                                f"Executive Summary (v{record.version}) — {summary}"
                            )[:1900]
                        },
                    }
                ],
            },
        },
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {
                "rich_text": [{"type": "text", "text": {"content": "Audited System Architecture (Mermaid.js)"}}]
            },
        },
        {
            "object": "block",
            "type": "code",
            "code": {
                "language": "mermaid",
                "rich_text": [{"type": "text", "text": {"content": record.mermaid_code[:1900]}}],
            },
        },
    ]

    if sequence_mermaid:
        blocks.extend(
            [
                {
                    "object": "block",
                    "type": "heading_2",
                    "heading_2": {
                        "rich_text": [{"type": "text", "text": {"content": "Request & Security Flow (Sequence Diagram)"}}]
                    },
                },
                {
                    "object": "block",
                    "type": "code",
                    "code": {
                        "language": "mermaid",
                        "rich_text": [{"type": "text", "text": {"content": sequence_mermaid[:1900]}}],
                    },
                },
            ]
        )

    blocks.append(
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {
                "rich_text": [{"type": "text", "text": {"content": "Security & Best-Practice Audit"}}]
            },
        }
    )

    for finding in record.audit_findings:
        line = (
            f"[{finding['severity']}] {finding['id']}: {finding['title']} "
            f"({finding['status']}) -> {finding['recommendation']}"
        )
        blocks.append(
            {
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {
                    "rich_text": [{"type": "text", "text": {"content": line[:1900]}}]
                },
            }
        )

    if key_tradeoffs:
        blocks.append(
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {
                    "rich_text": [{"type": "text", "text": {"content": "Key Architecture Tradeoffs"}}]
                },
            }
        )
        for item in key_tradeoffs:
            blocks.append(
                {
                    "object": "block",
                    "type": "bulleted_list_item",
                    "bulleted_list_item": {
                        "rich_text": [{"type": "text", "text": {"content": item[:1900]}}]
                    },
                }
            )

    if non_functional_notes:
        blocks.append(
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {
                    "rich_text": [{"type": "text", "text": {"content": "Non-Functional Requirements & Operations"}}]
                },
            }
        )
        for note in non_functional_notes:
            blocks.append(
                {
                    "object": "block",
                    "type": "bulleted_list_item",
                    "bulleted_list_item": {
                        "rich_text": [{"type": "text", "text": {"content": note[:1900]}}]
                    },
                }
            )

    if guardrail_notes:
        blocks.append(
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {
                    "rich_text": [{"type": "text", "text": {"content": "Guardrails Applied"}}]
                },
            }
        )
        for note in guardrail_notes:
            blocks.append(
                {
                    "object": "block",
                    "type": "bulleted_list_item",
                    "bulleted_list_item": {
                        "rich_text": [{"type": "text", "text": {"content": note[:1900]}}]
                    },
                }
            )

    blocks.append(
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {
                "rich_text": [{"type": "text", "text": {"content": "Official Documentation References"}}]
            },
        }
    )

    for src in record.sources:
        blocks.append(
            {
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {
                    "rich_text": [
                        {
                            "type": "text",
                            "text": {
                                "content": f"{src['title']}: ",
                                "link": {"url": src["url"]},
                            },
                        },
                        {
                            "type": "text",
                            "text": {"content": src.get("summary", "")[:400]},
                        },
                    ]
                },
            }
        )

    blocks.append(
        {
            "object": "block",
            "type": "heading_2",
            "heading_2": {
                "rich_text": [{"type": "text", "text": {"content": "Voice Revision History"}}]
            },
        }
    )

    for idx, prompt in enumerate(record.prompt_history, start=1):
        blocks.append(
            {
                "object": "block",
                "type": "numbered_list_item",
                "numbered_list_item": {
                    "rich_text": [{"type": "text", "text": {"content": f"v{idx}: {prompt}"[:1900]}}]
                },
            }
        )

    return blocks


def _render_markdown_preview(
    record: ArchitectureRecord,
    summary: str,
    sequence_mermaid: str = "",
    key_tradeoffs: list[str] | None = None,
    non_functional_notes: list[str] | None = None,
    guardrail_notes: list[str] | None = None,
) -> str:
    """Renders a clean local Markdown mirror of the Notion page for demos and tests."""
    lines = [
        f"# {record.title} (v{record.version})",
        "",
        f"> **Executive Summary:** {summary}",
        "",
        f"- **Project Key:** `{record.project_key}`",
        f"- **Updated At:** `{record.updated_at}`",
        f"- **Components ({len(record.components)}):** {', '.join(record.components)}",
        "",
        "## Audited System Architecture (Mermaid.js)",
        "",
        "```mermaid",
        record.mermaid_code,
        "```",
        "",
    ]

    if sequence_mermaid:
        lines.extend(
            [
                "## Request & Security Flow (Sequence Diagram)",
                "",
                "```mermaid",
                sequence_mermaid,
                "```",
                "",
            ]
        )

    lines.extend(["## Security & Best-Practice Audit", ""])

    for f in record.audit_findings:
        lines.append(
            f"- **[{f['severity']}] {f['id']} — {f['title']}** (`{f['status']}`): "
            f"{f['recommendation']} *(Added: `{f['added_component']}`)*"
        )

    if key_tradeoffs:
        lines.extend(["", "## Key Architecture Tradeoffs", ""])
        for item in key_tradeoffs:
            lines.append(f"- {item}")

    if non_functional_notes:
        lines.extend(["", "## Non-Functional Requirements & Operations", ""])
        for note in non_functional_notes:
            lines.append(f"- {note}")

    if guardrail_notes:
        lines.extend(["", "## Guardrails Applied", ""])
        for note in guardrail_notes:
            lines.append(f"- {note}")

    lines.extend(["", "## Official Documentation References", ""])
    for src in record.sources:
        lines.append(f"- [{src['title']}]({src['url']}) — {src.get('summary', '')}")

    lines.extend(["", "## Voice Revision History", ""])
    for idx, prompt in enumerate(record.prompt_history, start=1):
        lines.append(f"{idx}. **v{idx}:** {prompt}")

    lines.append("")
    return "\n".join(lines)


def publish_to_notion(
    record: ArchitectureRecord,
    summary: str,
    notion_api_key: str = "",
    parent_page_id: str = "",
    demo_mode: bool = True,
    preview_dir: Path | None = None,
    sequence_mermaid: str = "",
    key_tradeoffs: list[str] | None = None,
    non_functional_notes: list[str] | None = None,
    guardrail_notes: list[str] | None = None,
) -> PublishResult:
    """Creates or updates the Notion page; falls back to a local Markdown preview in demo mode."""
    target_dir = preview_dir or Path("output")
    target_dir.mkdir(parents=True, exist_ok=True)
    preview_file = target_dir / f"{record.project_key}.md"
    preview_file.write_text(
        _render_markdown_preview(
            record,
            summary,
            sequence_mermaid=sequence_mermaid,
            key_tradeoffs=key_tradeoffs,
            non_functional_notes=non_functional_notes,
            guardrail_notes=guardrail_notes,
        ),
        encoding="utf-8",
    )

    action = "updated" if record.notion_page_id or record.version > 1 else "created"

    if demo_mode or not notion_api_key or not parent_page_id or NotionClient is None:
        return PublishResult(
            mode="local_preview",
            page_id=record.notion_page_id or f"demo-{record.project_key}",
            url=record.notion_url or f"file://{preview_file.resolve()}",
            preview_path=str(preview_file),
            action=action,
        )

    client = NotionClient(auth=notion_api_key)
    blocks = _build_blocks(
        record,
        summary,
        sequence_mermaid=sequence_mermaid,
        key_tradeoffs=key_tradeoffs,
        non_functional_notes=non_functional_notes,
        guardrail_notes=guardrail_notes,
    )
    page_title = f"{record.title} (v{record.version})"

    if record.notion_page_id and not record.notion_page_id.startswith("demo-"):
        # Update existing page title and replace children with the latest audited spec.
        client.pages.update(
            page_id=record.notion_page_id,
            properties={"title": {"title": [{"text": {"content": page_title[:200]}}]}},
        )
        existing_children = client.blocks.children.list(block_id=record.notion_page_id).get("results", [])
        for child in existing_children:
            try:
                client.blocks.delete(block_id=child["id"])
            except Exception:
                pass
        client.blocks.children.append(block_id=record.notion_page_id, children=blocks)
        return PublishResult(
            mode="notion",
            page_id=record.notion_page_id,
            url=record.notion_url,
            preview_path=str(preview_file),
            action="updated",
        )

    created = client.pages.create(
        parent={"page_id": parent_page_id},
        properties={"title": {"title": [{"text": {"content": page_title[:200]}}]}},
        children=blocks,
    )
    return PublishResult(
        mode="notion",
        page_id=created["id"],
        url=created.get("url"),
        preview_path=str(preview_file),
        action="created",
    )
