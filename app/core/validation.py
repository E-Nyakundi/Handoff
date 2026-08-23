"""
Validation helpers that go beyond what a dataclass's __post_init__ can check
on its own — e.g. checks that require looking at the whole Workflow object,
or the filesystem.

Model-level structural validation (types, required fields, ID format,
duplicate IDs) lives in the dataclasses themselves (app/core/models.py) so
it's impossible to construct an invalid model in the first place. The
functions here are for checks that are contextual or environment-dependent.
"""

from __future__ import annotations

from pathlib import Path

from app.core.errors import SourceMissingError, ValidationError
from app.core.models import Workflow


def validate_workflow(workflow: Workflow) -> None:
    """Validate a workflow is internally consistent.

    Model construction already guarantees well-formed IDs and no duplicate
    source/artifact IDs. This adds the checks that only make sense once the
    whole workflow is assembled.
    """
    if not workflow.sources:
        raise ValidationError(
            f"Workflow {workflow.id!r} has no sources. At least one source is required."
        )

    known_profiles = {"generic"}  # extended by callers that pass in loaded profiles
    for source in workflow.sources:
        if not source.profile:
            raise ValidationError(f"Source {source.id!r} has no profile assigned")


def validate_source_paths(workflow: Workflow) -> None:
    """Confirm every source's configured local path currently exists.

    This is a filesystem check and is deliberately separate from
    validate_workflow(), which only checks in-memory consistency. Callers
    (e.g. the PACK engine) should call this immediately before touching
    the filesystem, not at workflow-load time, since paths can change
    between when a workflow is loaded and when it's used.
    """
    for source in workflow.sources:
        path = Path(source.path)
        if not path.exists():
            raise SourceMissingError(
                f"Source {source.name!r} ({source.id}) path does not exist: {source.path}"
            )
        if not path.is_dir():
            raise SourceMissingError(
                f"Source {source.name!r} ({source.id}) path is not a directory: {source.path}"
            )


def validate_artifact_paths(workflow: Workflow) -> None:
    """Confirm every artifact's configured local path currently exists and is a file."""
    for artifact in workflow.artifacts:
        path = Path(artifact.path)
        if not path.exists():
            raise SourceMissingError(
                f"Artifact {artifact.name!r} ({artifact.id}) path does not exist: {artifact.path}"
            )
        if not path.is_file():
            raise SourceMissingError(
                f"Artifact {artifact.name!r} ({artifact.id}) path is not a file: {artifact.path}"
            )
