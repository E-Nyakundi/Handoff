"""
Manifest generation (§29, Phase 3 scope).

Wires the pieces Phase 1/2 already built — a persisted `Workflow`, its
fingerprint (app/workflows/fingerprint.py), and its next sequence number
(app/workflows/manager.py's reserve/commit contract) — into a real
`Manifest` instance matching the shape in §4.

This module does not create archives or write any package to disk —
that's PACK (Phase 4). It only builds the `Manifest` *object* that
Phase 4's PACK will serialize into `manifest.json` once source archives
actually exist. Because of that, this module also owns the naming
convention for where each source's archive and each context artifact
will live inside a package, so Phase 4 doesn't have to reinvent it:

    source "backend"                  -> sources/backend.zip
    artifact "build-plan" (build-plan.md) -> context/build-plan.md

Deliberately does **not** call `WorkflowManager.commit_sequence()`.
Building a manifest must stay side-effect-free with respect to the
sequence counter — only a fully successful PACK (Phase 4) is allowed to
advance it (§9/§11). Calling `peek_next_sequence()` here is safe because
it's read-only.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import PurePosixPath

from app.core.models import (
    Artifact,
    DEFAULT_PROTOCOL,
    Manifest,
    ManifestContextEntry,
    ManifestPackageInfo,
    ManifestSourceEntry,
    ManifestWorkflowRef,
    Protocol,
    Source,
    Workflow,
)
from app.workflows.fingerprint import compute_fingerprint
from app.workflows.manager import WorkflowManager

DEFAULT_PACKAGE_TYPE = "development_handoff"


def source_archive_name(source: Source) -> str:
    """Where this source's archive will live inside the package (§17)."""
    return f"sources/{source.id}.zip"


def context_entry_path(artifact: Artifact) -> str:
    """Where this context artifact will live inside the package (§17).

    Reuses the artifact's own file extension (e.g. `.md`, `.pdf`) so the
    packaged copy stays openable/recognizable by extension, but the
    filename itself is the artifact's stable ID rather than its original
    local filename — two artifacts on different developer machines
    named the same thing on disk shouldn't collide, and an artifact
    renamed locally shouldn't change what's inside an already-issued
    package's manifest.
    """
    suffix = PurePosixPath(artifact.path.replace("\\", "/")).suffix
    return f"context/{artifact.id}{suffix}"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_manifest(
    workflow: Workflow,
    *,
    sequence: int,
    protocol: Protocol = DEFAULT_PROTOCOL,
    package_type: str = DEFAULT_PACKAGE_TYPE,
    created_at: str | None = None,
) -> Manifest:
    """Build a `Manifest` for `workflow` at a specific `sequence` number.

    Pure function of its arguments — no filesystem access, no sequence
    reservation. `sequence` is the caller's responsibility to obtain
    (normally via `WorkflowManager.peek_next_sequence`) and later commit
    only after PACK fully succeeds. See `build_manifest_for_workflow`
    for the convenience path that does this against a real
    `WorkflowManager`.
    """
    workflow_ref = ManifestWorkflowRef(
        id=workflow.id,
        name=workflow.name,
        fingerprint=compute_fingerprint(workflow),
    )
    package_info = ManifestPackageInfo(
        type=package_type,
        sequence=sequence,
        created_at=created_at or _utc_now_iso(),
    )
    sources = [
        ManifestSourceEntry(id=s.id, name=s.name, archive=source_archive_name(s))
        for s in workflow.sources
    ]
    context = [
        ManifestContextEntry(id=a.id, name=a.name, path=context_entry_path(a))
        for a in workflow.artifacts
    ]
    return Manifest(
        format="handoff",
        format_version=1,
        protocol=protocol.as_manifest_ref(),
        workflow=workflow_ref,
        package=package_info,
        sources=sources,
        context=context,
    )


def build_manifest_for_workflow(
    workflow_id: str,
    workflow_manager: WorkflowManager,
    *,
    protocol: Protocol = DEFAULT_PROTOCOL,
    package_type: str = DEFAULT_PACKAGE_TYPE,
    created_at: str | None = None,
) -> Manifest:
    """Load `workflow_id` from `workflow_manager` and build its next manifest.

    This is the function Phase 4's PACK will call: it reloads the
    workflow fresh from disk (so the fingerprint reflects exactly what's
    persisted, not a possibly-stale in-memory copy) and peeks the
    sequence number that PACK should build with. The caller is
    responsible for calling `workflow_manager.commit_sequence(workflow_id,
    manifest.package.sequence)` — and only that — once the package this
    manifest describes has been fully written and validated.
    """
    workflow = workflow_manager.load(workflow_id)
    sequence = workflow_manager.peek_next_sequence(workflow_id)
    return build_manifest(
        workflow,
        sequence=sequence,
        protocol=protocol,
        package_type=package_type,
        created_at=created_at,
    )
