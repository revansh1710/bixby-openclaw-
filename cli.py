"""CLI entrypoint for local testing and demo recording."""

from __future__ import annotations

import argparse
import json

from config import load_settings
from orchestrator import OpenClawOrchestrator


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the Bixby -> OpenClaw -> Notion architecture pipeline."
    )
    parser.add_argument("prompt", help="Voice prompt or architecture requirement.")
    parser.add_argument(
        "--project",
        default=None,
        help="Optional project key to create/update a specific Notion page.",
    )
    parser.add_argument(
        "--update-latest",
        action="store_true",
        help="Update the most recently created architecture spec in place.",
    )
    parser.add_argument(
        "--title",
        default=None,
        help="Optional custom architecture title.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print full JSON result instead of summary output.",
    )
    args = parser.parse_args()

    settings = load_settings()
    orchestrator = OpenClawOrchestrator(settings)
    result = orchestrator.run(
        prompt=args.prompt,
        project_key=args.project,
        update_latest=args.update_latest,
        title_override=args.title,
    )

    if args.json:
        print(json.dumps(result.to_dict(), indent=2))
        return

    print(f"\n[{result.action.upper()}] {result.title} (v{result.version})")
    print(f"Project key : {result.project_key}")
    print(f"Spoken reply: {result.spoken_response}")
    print(f"Audit gaps  : {result.audit_gap_count} auto-remediated")
    print(f"Diagram     : valid={result.diagram_valid} (iterations={result.diagram_iterations})")
    print(f"Published   : {result.publish['mode']} -> {result.publish['url']}\n")


if __name__ == "__main__":
    main()
