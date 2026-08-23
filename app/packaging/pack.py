"""
PACK (§16, Phase 4).

```text
Load workflow
      |
Validate workflow
      |
Validate sources
      |
Create temporary workspace
      |
Filter/copy sources
      |
Copy context
      |
Generate protocol
      |
Generate manifest
      |
Create source archives
      |
Create parent archive
      |
Validate package
      |
Commit sequence
      |
Return package
```

Non-destructive by design: every filesystem read comes from
`app/rules/matcher.py`'s `scan_source()` (already exclusion-aware) or a
plain file copy of a context artifact; nothing is ever written back into
a source or artifact's original location. The only new files this
module creates live in a throwaway temporary directory and the final
output package.

`workflow_manager.commit_sequence()` — the only mutation this module
performs against persistent state — is deliberately the *last* thing
that happens, and only after the package has been built AND
independently re-validated by re-opening the archive it just wrote. If
anything fails before that point, the workflow's `last_sequence` is
untouched (§11's "16 -> 17 success / 16 -> 16 failure" rule) and any
partial output file is removed rather than left behind looking valid.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from app.core.errors import PackageError
from app.core.models import (
    DEFAULT_PROTOCOL,
    Manifest,
    Package,
    Protocol,
    RuleProfile,
    Workflow,
)
from app.core.validation import validate_artifact_paths, validate_source_paths, validate_workflow
from app.manifests.builder import (
    DEFAULT_PACKAGE_TYPE,
    build_manifest,
    context_entry_path,
)
from app.packaging.safety import assert_safe_archive_members
from app.protocol.generator import generate_protocol_document
from app.rules.matcher import scan_source
from app.rules.resolver import resolve_source_rules
from app.workflows.manager import WorkflowManager

PROTOCOL_DOCUMENT_ARCNAME = "protocol/HANDOFF_PROTOCOL.md"
MANIFEST_ARCNAME = "manifest.json"


def output_filename(workflow_id: str, sequence: int) -> str:
    """The package filename convention from §11: `<workflow_id>-<seq:03d>.zip`."""
    return f"{workflow_id}-{sequence:03d}.zip"


def pack_workflow(
    workflow_id: str,
    workflow_manager: WorkflowManager,
    profiles: dict[str, RuleProfile],
    output_dir: str | Path,
    *,
    protocol: Protocol = DEFAULT_PROTOCOL,
    package_type: str = DEFAULT_PACKAGE_TYPE,
    created_at: str | None = None,
) -> Package:
    """Run a full PACK for `workflow_id` and return the resulting `Package`.

    `profiles` is a dict of profile id -> RuleProfile (e.g. from
    `ProfileLoader.load_all()`), used to resolve each source's effective
    exclusion rules. Raises on any failure; the workflow's sequence
    counter is only advanced if every step below succeeds.
    """
    workflow = workflow_manager.load(workflow_id)
    validate_workflow(workflow)
    validate_source_paths(workflow)
    validate_artifact_paths(workflow)

    sequence = workflow_manager.peek_next_sequence(workflow_id)
    manifest = build_manifest(
        workflow,
        sequence=sequence,
        protocol=protocol,
        package_type=package_type,
        created_at=created_at,
    )
    protocol_document = generate_protocol_document(protocol)

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / output_filename(workflow.id, sequence)

    try:
        with tempfile.TemporaryDirectory(prefix="handoff-pack-") as tmp_name:
            workspace = Path(tmp_name)
            _write_protocol_document(workspace, protocol_document)
            _write_source_archives(workspace, workflow, profiles)
            _write_context_files(workspace, workflow)
            _write_manifest(workspace, manifest)
            _build_parent_archive(workspace, output_path)

        validate_package(output_path, manifest)
    except Exception:
        output_path.unlink(missing_ok=True)
        raise

    # Only after the package is written AND independently re-validated
    # does the sequence counter advance (§9/§11).
    workflow_manager.commit_sequence(workflow_id, sequence)

    return Package(path=str(output_path), manifest=manifest)


# --- workspace assembly ------------------------------------------------


def _write_protocol_document(workspace: Path, protocol_document: str) -> None:
    protocol_dir = workspace / "protocol"
    protocol_dir.mkdir(parents=True, exist_ok=True)
    (protocol_dir / "HANDOFF_PROTOCOL.md").write_text(protocol_document, encoding="utf-8")


def _write_source_archives(
    workspace: Path, workflow: Workflow, profiles: dict[str, RuleProfile]
) -> None:
    if not workflow.sources:
        return
    sources_dir = workspace / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)
    for source in workflow.sources:
        rules = resolve_source_rules(source, profiles)
        archive_path = sources_dir / f"{source.id}.zip"
        source_root = Path(source.path)
        with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for relative_path in scan_source(source_root, rules):
                zf.write(source_root / relative_path, arcname=relative_path)


def _write_context_files(workspace: Path, workflow: Workflow) -> None:
    if not workflow.artifacts:
        return
    context_dir = workspace / "context"
    context_dir.mkdir(parents=True, exist_ok=True)
    for artifact in workflow.artifacts:
        # context_entry_path() returns e.g. "context/build-plan.md" -- we
        # only need the filename here since we're already inside
        # workspace/context/.
        dest_name = Path(context_entry_path(artifact)).name
        shutil.copy2(artifact.path, context_dir / dest_name)


def _write_manifest(workspace: Path, manifest: Manifest) -> None:
    payload = json.dumps(manifest.to_dict(), indent=2, ensure_ascii=False, sort_keys=False)
    (workspace / MANIFEST_ARCNAME).write_text(payload + "\n", encoding="utf-8")


def _build_parent_archive(workspace: Path, output_path: Path) -> None:
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as parent_zip:
        for file_path in sorted(workspace.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(workspace).as_posix()
                parent_zip.write(file_path, arcname=arcname)


# --- post-build validation -----------------------------------------------


def validate_package(package_path: str | Path, manifest: Manifest) -> None:
    """Re-open a just-built (or received) package and check it's structurally
    sound against its own manifest.

    Checked:
        - every archive member name is safe (§21) -- defensive here since
          Handoff wrote every name itself, but this is the same check
          UNPACK (Phase 5) will run against untrusted incoming packages,
          so it lives in one shared place (app/packaging/safety.py);
        - the protocol document and manifest.json are both present;
        - every source's declared archive and every context artifact's
          declared path actually exist as members of the package.

    Raises PackageError (or UnsafeArchivePathError, a PackageError
    subclass) on the first problem found.
    """
    package_path = Path(package_path)
    if not package_path.exists():
        raise PackageError(f"Package does not exist: {package_path}")

    with zipfile.ZipFile(package_path) as zf:
        names = zf.namelist()
        assert_safe_archive_members(names)
        name_set = set(names)

        if MANIFEST_ARCNAME not in name_set:
            raise PackageError(f"Package is missing {MANIFEST_ARCNAME!r}")
        if PROTOCOL_DOCUMENT_ARCNAME not in name_set:
            raise PackageError(f"Package is missing {PROTOCOL_DOCUMENT_ARCNAME!r}")

        for source_entry in manifest.sources:
            if source_entry.archive not in name_set:
                raise PackageError(
                    f"Manifest references source archive {source_entry.archive!r} "
                    "which is not present in the package"
                )
        for context_entry in manifest.context:
            if context_entry.path not in name_set:
                raise PackageError(
                    f"Manifest references context file {context_entry.path!r} "
                    "which is not present in the package"
                )
