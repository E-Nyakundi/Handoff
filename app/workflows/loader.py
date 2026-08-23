"""
Low-level load/save of a single workflow to/from a JSON file on disk.

This module knows nothing about the workflows/ directory convention or
sequence-commit atomicity — that's app/workflows/manager.py. This module
just turns a Workflow into a file and back, safely.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from app.core.errors import ManifestError, ValidationError
from app.core.models import Workflow


def load_workflow_file(path: str | Path) -> Workflow:
    """Load and validate a workflow from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise ManifestError(f"Workflow file does not exist: {file_path}")
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"Workflow file is not valid JSON: {file_path} ({exc})") from exc
    try:
        return Workflow.from_dict(data)
    except KeyError as exc:
        raise ValidationError(f"Workflow file missing required field: {exc}") from exc


def save_workflow_file(workflow: Workflow, path: str | Path) -> None:
    """Write a workflow to a JSON file atomically.

    Writes to a temp file in the same directory, then renames it over the
    target. This avoids ever leaving a half-written or corrupt workflow
    file on disk if the process is interrupted mid-write — which matters
    a lot here since this is also how `last_sequence` gets committed
    (§9): a torn write must never look like a successful commit.
    """
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    data = workflow.to_dict()
    payload = json.dumps(data, indent=2, sort_keys=False) + "\n"

    fd, tmp_name = tempfile.mkstemp(
        dir=str(file_path.parent), prefix=f".{file_path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
            tmp_file.write(payload)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_name, file_path)
    except BaseException:
        # Best-effort cleanup of the temp file if something went wrong
        # before the atomic rename completed.
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
