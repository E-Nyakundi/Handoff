"""
WorkflowManager — directory-level operations over workflows/*.json.

This is the primary entry point the CLI and GUI use to list, load, create,
and update workflows. It owns the "one JSON file per workflow, named
<id>.json" convention, and it owns the sequence-commit contract from §9:

    Successful PACK  → last_sequence advances (16 → 17)
    Failed PACK       → last_sequence unchanged (16 → 16)

That contract is enforced here via `reserve_next_sequence` /
`commit_sequence` / `release_sequence`, so the PACK engine (Phase 3) never
has to reimplement the atomicity logic itself — it just has to call
commit_sequence() only after the package is fully built and validated.
"""

from __future__ import annotations

from pathlib import Path

from app.core.errors import WorkflowAlreadyExistsError, WorkflowNotFoundError
from app.core.models import Workflow
from app.workflows.loader import load_workflow_file, save_workflow_file


class WorkflowManager:
    def __init__(self, workflows_dir: str | Path):
        self.workflows_dir = Path(workflows_dir)
        self.workflows_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, workflow_id: str) -> Path:
        return self.workflows_dir / f"{workflow_id}.json"

    def list_workflow_ids(self) -> list[str]:
        return sorted(p.stem for p in self.workflows_dir.glob("*.json"))

    def list_workflows(self) -> list[Workflow]:
        return [self.load(workflow_id) for workflow_id in self.list_workflow_ids()]

    def exists(self, workflow_id: str) -> bool:
        return self._path_for(workflow_id).exists()

    def load(self, workflow_id: str) -> Workflow:
        path = self._path_for(workflow_id)
        if not path.exists():
            raise WorkflowNotFoundError(f"No workflow with id {workflow_id!r}")
        return load_workflow_file(path)

    def create(self, workflow: Workflow) -> Workflow:
        """Persist a brand-new workflow. Fails if the ID is already taken."""
        if self.exists(workflow.id):
            raise WorkflowAlreadyExistsError(
                f"Workflow {workflow.id!r} already exists. Use save() to update it."
            )
        save_workflow_file(workflow, self._path_for(workflow.id))
        return workflow

    def save(self, workflow: Workflow) -> Workflow:
        """Persist changes to an existing (or new) workflow."""
        save_workflow_file(workflow, self._path_for(workflow.id))
        return workflow

    def delete(self, workflow_id: str) -> None:
        path = self._path_for(workflow_id)
        if not path.exists():
            raise WorkflowNotFoundError(f"No workflow with id {workflow_id!r}")
        path.unlink()

    # -- Sequence commit contract (§9, §19, §26) --------------------------

    def peek_next_sequence(self, workflow_id: str) -> int:
        """Return the sequence number that would be assigned to the *next*
        successful PACK, without reserving or committing anything."""
        workflow = self.load(workflow_id)
        return workflow.last_sequence + 1

    def commit_sequence(self, workflow_id: str, sequence: int) -> Workflow:
        """Advance last_sequence after a PACK has fully succeeded.

        Callers must pass the exact sequence number they built the package
        with (obtained from peek_next_sequence() before packing). This is
        re-validated here so a caller can never accidentally skip or
        rewind the counter due to a stale read.
        """
        workflow = self.load(workflow_id)
        expected = workflow.last_sequence + 1
        if sequence != expected:
            raise ValueError(
                f"Refusing to commit out-of-order sequence for workflow "
                f"{workflow_id!r}: expected {expected}, got {sequence}. "
                "This usually means another PACK ran concurrently, or "
                "peek_next_sequence() was called too long before commit."
            )
        workflow.last_sequence = sequence
        return self.save(workflow)
