"""Mermaid.js diagram synthesizer with deterministic validation and self-healing repair."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class DiagramResult:
    mermaid_code: str
    valid: bool
    iterations: int
    repairs_applied: list[str]


_VALID_HEADERS = (
    "flowchart TD",
    "flowchart LR",
    "flowchart TB",
    "flowchart RL",
    "graph TD",
    "graph LR",
)


def _node_id(index: int) -> str:
    return f"N{index}"


def _safe_label(text: str) -> str:
    """Escapes characters that commonly break Mermaid parsing."""
    cleaned = text.replace('"', "'").replace("\n", " ").strip()
    return cleaned


def synthesize_mermaid(title: str, components: list[str]) -> str:
    """Builds a clean, layered Mermaid flowchart from audited components."""
    lines: list[str] = ["flowchart LR"]
    lines.append(f'    subgraph TitleBox["{_safe_label(title)}"]')

    edge_components: list[tuple[str, str]] = []
    core_components: list[tuple[str, str]] = []
    security_components: list[tuple[str, str]] = []
    data_components: list[tuple[str, str]] = []

    for idx, comp in enumerate(components, start=1):
        nid = _node_id(idx)
        low = comp.lower()
        if any(k in low for k in ("bixby", "client", "webhook", "api gateway")):
            edge_components.append((nid, comp))
        elif any(k in low for k in ("secret", "hmac", "audit log", "dlq", "tls/acl", "auth")):
            security_components.append((nid, comp))
        elif any(k in low for k in ("db", "postgres", "mysql", "mongo", "redis", "cache", "notion", "queue", "kafka")):
            data_components.append((nid, comp))
        else:
            core_components.append((nid, comp))

    def _emit_group(group_id: str, group_label: str, items: list[tuple[str, str]]) -> None:
        if not items:
            return
        lines.append(f'        subgraph {group_id}["{group_label}"]')
        for nid, label in items:
            lines.append(f'            {nid}["{_safe_label(label)}"]')
        lines.append("        end")

    _emit_group("Edge", "Edge and Ingress", edge_components)
    _emit_group("Core", "Core Orchestration", core_components)
    _emit_group("Data", "State, Queue and Data", data_components)
    _emit_group("Sec", "Security and Audit Controls", security_components)
    lines.append("    end")

    # Wire primary horizontal flow: Edge -> Core -> Data
    ordered_flow = edge_components + core_components + data_components
    for (src_id, _), (dst_id, _) in zip(ordered_flow, ordered_flow[1:]):
        lines.append(f"    {src_id} --> {dst_id}")

    # Connect security/resilience controls as dashed guard edges.
    anchor = (core_components or edge_components or data_components)[0][0] if ordered_flow else None
    if anchor:
        for sec_id, _ in security_components:
            lines.append(f"    {sec_id} -.-> {anchor}")

    return "\n".join(lines)


def validate_mermaid(code: str) -> list[str]:
    """Returns a list of syntax errors found in a Mermaid flowchart."""
    errors: list[str] = []
    stripped = code.strip()
    if not stripped:
        return ["Empty Mermaid diagram"]

    lines = [line.rstrip() for line in stripped.splitlines() if line.strip()]
    first = lines[0].strip()
    if not any(first.startswith(h) for h in _VALID_HEADERS):
        errors.append(f"Invalid or missing Mermaid header: '{first}'")

    subgraph_depth = 0
    for idx, line in enumerate(lines, start=1):
        s = line.strip()
        if s.startswith("subgraph "):
            subgraph_depth += 1
        elif s == "end":
            subgraph_depth -= 1
            if subgraph_depth < 0:
                errors.append(f"Line {idx}: unmatched 'end'")

        # Detect unquoted labels with parentheses inside square brackets: A[Foo (Bar)]
        if re.search(r'\[[^"\]]*\([^)\]]*\)[^"\]]*\]', s):
            errors.append(f"Line {idx}: unquoted parentheses inside node label")

        # Balanced quotes check
        if s.count('"') % 2 != 0:
            errors.append(f"Line {idx}: unbalanced double quotes")

    if subgraph_depth > 0:
        errors.append(f"Missing {subgraph_depth} closing 'end' statement(s) for subgraph")

    if "-->" not in stripped and "-.->" not in stripped:
        errors.append("Diagram contains no edges")

    return errors


def repair_mermaid(code: str) -> tuple[str, list[str]]:
    """Attempts deterministic self-healing fixes on common Mermaid syntax issues."""
    repairs: list[str] = []
    lines = [line.rstrip() for line in code.strip().splitlines() if line.strip()]
    if not lines:
        return "flowchart LR\n    A[\"System\"] --> B[\"Database\"]", ["Replaced empty diagram with minimal flowchart"]

    # 1. Ensure valid header
    if not any(lines[0].strip().startswith(h) for h in _VALID_HEADERS):
        lines.insert(0, "flowchart LR")
        repairs.append("Prepended missing 'flowchart LR' header")

    fixed_lines: list[str] = []
    subgraph_depth = 0
    for line in lines:
        s = line.strip()

        # 2. Quote labels containing parentheses: ID[Foo (Bar)] -> ID["Foo (Bar)"]
        new_line = re.sub(
            r'\[([^"\]]*\([^)\]]*\)[^"\]]*)\]',
            lambda m: f'["{m.group(1)}"]',
            line,
        )
        if new_line != line:
            repairs.append("Quoted Mermaid node label containing parentheses")
            line = new_line

        # 3. Strip dangling unmatched quotes
        if line.count('"') % 2 != 0:
            line = line.replace('"', "")
            repairs.append("Removed unbalanced quote")

        # 4. Track subgraph balance
        if s.startswith("subgraph "):
            subgraph_depth += 1
        elif s == "end":
            if subgraph_depth == 0:
                repairs.append("Dropped unmatched 'end'")
                continue
            subgraph_depth -= 1

        fixed_lines.append(line)

    while subgraph_depth > 0:
        fixed_lines.append("    end")
        subgraph_depth -= 1
        repairs.append("Appended missing 'end' for subgraph")

    return "\n".join(fixed_lines), repairs


def generate_validated_diagram(
    title: str,
    components: list[str],
    initial_code: str | None = None,
    max_attempts: int = 3,
) -> DiagramResult:
    """Synthesizes and validates Mermaid, auto-healing up to max_attempts times."""
    code = initial_code if initial_code is not None else synthesize_mermaid(title, components)
    all_repairs: list[str] = []

    for attempt in range(1, max_attempts + 1):
        errors = validate_mermaid(code)
        if not errors:
            return DiagramResult(
                mermaid_code=code,
                valid=True,
                iterations=attempt,
                repairs_applied=all_repairs,
            )
        code, repairs = repair_mermaid(code)
        all_repairs.extend(repairs or errors)

    final_errors = validate_mermaid(code)
    return DiagramResult(
        mermaid_code=code,
        valid=not final_errors,
        iterations=max_attempts,
        repairs_applied=all_repairs,
    )


def synthesize_sequence_diagram(title: str, components: list[str]) -> str:
    """Builds a clean Mermaid sequenceDiagram showing request flow & security checks."""
    low = " ".join(components).lower()
    has_gateway = any(k in low for k in ("api gateway", "hmac", "auth", "waf"))
    has_queue = any(k in low for k in ("sqs", "kafka", "queue"))
    has_cache = any(k in low for k in ("redis", "cache"))
    has_db = any(k in low for k in ("postgres", "mysql", "mongo", "db", "database"))

    lines = [
        "sequenceDiagram",
        "    autonumber",
        '    participant Client as Client / Caller',
    ]
    if has_gateway:
        lines.append('    participant Edge as API Gateway & Auth')
    lines.append('    participant Svc as Core Service')
    if has_cache:
        lines.append('    participant Cache as Redis Cache')
    if has_queue:
        lines.append('    participant Queue as Async Queue / Bus')
    if has_db:
        lines.append('    participant DB as Primary Database')
    lines.append('    participant Audit as Audit Logs & IAM')

    first_hop = "Edge" if has_gateway else "Svc"
    lines.append(f"    Client->>+{first_hop}: HTTPS Request (signed)")
    if has_gateway:
        lines.append("    Edge->>Audit: Verify token, HMAC & rate limit")
        lines.append("    Edge->>+Svc: Forward validated request")
    if has_cache:
        lines.append("    Svc->>Cache: Lookup (TLS + ACL)")
        lines.append("    Cache-->>Svc: Hit or Miss")
    if has_queue:
        lines.append("    Svc->>Queue: Publish event (with DLQ)")
    if has_db:
        lines.append("    Svc->>DB: Transactional read/write (TLS)")
        lines.append("    DB-->>Svc: Commit ACK")
    lines.append("    Svc->>Audit: Emit structured audit log")
    if has_gateway:
        lines.append("    Svc-->>-Edge: 200 OK / Accepted")
        lines.append("    Edge-->>-Client: JSON Response")
    else:
        lines.append("    Svc-->>-Client: JSON Response")

    return "\n".join(lines)


def validate_sequence_diagram(code: str) -> list[str]:
    """Basic validation for generated Mermaid sequenceDiagram code."""
    errors: list[str] = []
    lines = [ln.strip() for ln in code.strip().splitlines() if ln.strip()]
    if not lines or lines[0] != "sequenceDiagram":
        errors.append("Sequence diagram must start with 'sequenceDiagram'")
    if not any("->>" in ln or "-->>" in ln for ln in lines):
        errors.append("Sequence diagram contains no message arrows")
    return errors

