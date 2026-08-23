"""
Handoff entry point.

With no arguments, lists configured workflows (unchanged from earlier
phases). With arguments, dispatches to the Phase 6 CLI
(app/cli/main.py), which is the actual `handoff <command>` interface —
see that module for `workflow validate` / `pack` / `inspect` / `unpack`.
"""

from __future__ import annotations

import sys
from pathlib import Path

from app.workflows.manager import WorkflowManager

ROOT = Path(__file__).parent
WORKFLOWS_DIR = ROOT / "workflows"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        from app.cli.main import main as cli_main

        return cli_main(argv)

    manager = WorkflowManager(WORKFLOWS_DIR)
    ids = manager.list_workflow_ids()
    if not ids:
        print("No workflows configured yet.")
        print(f"Workflow files live in: {WORKFLOWS_DIR}")
        print("Run 'python main.py --help' to see available commands.")
        return 0

    print("Workflows:")
    for workflow_id in ids:
        workflow = manager.load(workflow_id)
        print(f"  {workflow.id}  ({len(workflow.sources)} sources, "
              f"last_sequence={workflow.last_sequence})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
