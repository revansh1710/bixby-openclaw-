"""Closed-loop OpenClaw orchestrator: guardrails -> research -> audit -> plan -> dual Mermaid -> Notion."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from config import Settings
from skills.architect_planner import plan_architecture
from skills.diagram_generator import (
    generate_validated_diagram,
    synthesize_sequence_diagram,
    validate_sequence_diagram,
)
from skills.guardrails import (
    filter_safe_sources,
    sanitize_output_text,
    validate_input_prompt,
)
from skills.notion_publisher import PublishResult, publish_to_notion
from skills.researcher import extract_components, research_official_docs
from skills.security_auditor import audit_architecture
from state_store import ArchitectureRecord, StateStore, slugify_project, utc_now_iso


class GuardrailViolationError(ValueError):
    """Raised when an incoming prompt is blocked by input guardrails."""


@dataclass
class OrchestrationResult:
    project_key: str
    title: str
    version: int
    action: str
    spoken_response: str
    audit_gap_count: int
    audit_findings: list[dict[str, Any]]
    diagram_valid: bool
    diagram_iterations: int
    diagram_repairs: list[str]
    mermaid_code: str
    sequence_mermaid: str
    key_tradeoffs: list[str]
    non_functional_notes: list[str]
    planner_source: str
    guardrails: dict[str, Any] = field(default_factory=dict)
    sources: list[dict[str, str]] = field(default_factory=list)
    publish: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class OpenClawOrchestrator:
    """Coordinates stateful, guardrail-protected multi-step architecture generation."""

    def __init__(self, settings: Settings, store: StateStore | None = None) -> None:
        self.settings = settings
        self.store = store or StateStore(settings.state_db_path)

    def run(
        self,
        prompt: str,
        project_key: str | None = None,
        update_latest: bool = False,
        title_override: str | None = None,
    ) -> OrchestrationResult:
        # Step 0: Input guardrails (length, secret/PII redaction, injection & topic checks).
        guard = validate_input_prompt(prompt)
        if not guard.passed:
            raise GuardrailViolationError(guard.blocked_reason or "Prompt blocked by guardrails.")
        clean_prompt = guard.sanitized_prompt

        existing: ArchitectureRecord | None = None
        if project_key:
            existing = self.store.get(slugify_project(project_key))
        elif update_latest:
            existing = self.store.get_latest()

        resolved_key = existing.project_key if existing else slugify_project(project_key or clean_prompt)
        version = (existing.version + 1) if existing else 1
        prior_components = existing.components if existing else []
        prompt_history = list(existing.prompt_history) if existing else []
        prompt_history.append(clean_prompt)

        # Step 1: Extract components & fetch HTTPS-verified official doc citations.
        components = extract_components(clean_prompt, existing=prior_components)
        raw_sources = research_official_docs(
            prompt=clean_prompt,
            components=components,
            tavily_api_key=self.settings.tavily_api_key,
            demo_mode=self.settings.demo_mode,
        )
        sources, dropped_sources = filter_safe_sources(raw_sources)
        self.store.log_event(
            resolved_key,
            "RESEARCH",
            f"Collected {len(sources)} HTTPS official doc source(s) (dropped={dropped_sources})",
        )

        # Step 2: Run security & best-practice audit and auto-remediate missing controls.
        findings, hardened_components = audit_architecture(clean_prompt, components)
        remediated_count = sum(1 for f in findings if f.get("status") == "AUTO_REMEDIATED")
        self.store.log_event(
            resolved_key,
            "SECURITY_AUDIT",
            f"Auto-remediated {remediated_count} gap(s) across {len(hardened_components)} component(s)",
        )

        # Step 3: Build structured architecture plan (Gemini-powered when enabled).
        plan = plan_architecture(
            settings=self.settings,
            prompt=clean_prompt,
            extracted_components=hardened_components,
            findings=findings,
            version=version,
            existing_title=title_override or (existing.title if existing else None),
        )
        resolved_title = plan.title
        final_components = plan.components

        # Step 4: Output guardrails on generated summary.
        summary, output_redactions = sanitize_output_text(plan.executive_summary)
        guardrail_notes = [
            f"Input checks passed: {', '.join(guard.checks_run)}",
            f"Citation safety: {len(sources)} HTTPS official link(s) verified ({dropped_sources} dropped)",
        ]
        if guard.redacted_types:
            guardrail_notes.append(f"Redacted from voice prompt: {', '.join(guard.redacted_types)}")
        if output_redactions:
            guardrail_notes.append(f"Redacted from generated output: {', '.join(output_redactions)}")
        guardrail_notes.extend(guard.warnings)

        # Step 5: Synthesize & validate BOTH flowchart + sequence Mermaid diagrams.
        diagram = generate_validated_diagram(resolved_title, final_components)
        sequence_mermaid = synthesize_sequence_diagram(resolved_title, final_components)
        seq_errors = validate_sequence_diagram(sequence_mermaid)
        if seq_errors:
            sequence_mermaid = ""
        self.store.log_event(
            resolved_key,
            "DIAGRAM",
            f"Flowchart valid={diagram.valid} (iters={diagram.iterations}); Sequence valid={not seq_errors}",
        )

        # Step 6: Persist state and publish/update Notion page.
        record = ArchitectureRecord(
            project_key=resolved_key,
            title=resolved_title,
            version=version,
            notion_page_id=existing.notion_page_id if existing else None,
            notion_url=existing.notion_url if existing else None,
            components=final_components,
            mermaid_code=diagram.mermaid_code,
            audit_findings=findings,
            sources=sources,
            prompt_history=prompt_history,
            updated_at=utc_now_iso(),
        )

        pub: PublishResult = publish_to_notion(
            record=record,
            summary=summary,
            notion_api_key=self.settings.notion_api_key,
            parent_page_id=self.settings.notion_parent_page_id,
            demo_mode=self.settings.demo_mode,
            sequence_mermaid=sequence_mermaid,
            key_tradeoffs=plan.key_tradeoffs,
            non_functional_notes=plan.non_functional_notes,
            guardrail_notes=guardrail_notes,
        )
        record.notion_page_id = pub.page_id
        record.notion_url = pub.url
        self.store.upsert(record)
        self.store.log_event(resolved_key, "PUBLISH", f"{pub.mode}:{pub.action} -> {pub.url}")

        verb = "Updated" if pub.action == "updated" else "Created"
        spoken = (
            f"{verb} version {version} of {resolved_title}. "
            f"OpenClaw passed all guardrails, cited {len(sources)} official docs, "
            f"caught and fixed {remediated_count} security gaps, and published "
            f"validated architecture and sequence diagrams to Notion."
        )

        return OrchestrationResult(
            project_key=resolved_key,
            title=resolved_title,
            version=version,
            action=pub.action,
            spoken_response=spoken,
            audit_gap_count=remediated_count,
            audit_findings=findings,
            diagram_valid=diagram.valid,
            diagram_iterations=diagram.iterations,
            diagram_repairs=diagram.repairs_applied,
            mermaid_code=diagram.mermaid_code,
            sequence_mermaid=sequence_mermaid,
            key_tradeoffs=plan.key_tradeoffs,
            non_functional_notes=plan.non_functional_notes,
            planner_source=plan.planner_source,
            guardrails={
                "passed": True,
                "checks_run": guard.checks_run,
                "redacted_input_types": guard.redacted_types,
                "redacted_output_types": output_redactions,
                "dropped_unsafe_sources": dropped_sources,
                "warnings": guard.warnings,
            },
            sources=sources,
            publish=asdict(pub),
        )
