"""
UNPACK (§20, Phase 5).

```text
Select returned package
        |
Read manifest
        |
Read protocol/version
        |
Validate package
        |
Resolve workflow
        |
Verify fingerprint
        |
Resolve local destinations
        |
Calculate affected files
        |
Create backup
        |
Apply changes
        |
Verify
```

A returned package is untrusted input: it may come back from a session
that ran on someone else's machine, a stale package built against an
older workflow configuration, or (in the worst case) a hand-crafted
archive. Every step before "Apply changes" exists to make sure Handoff
never writes anything until it's confident the package is what it
claims to be and lands exactly where local configuration says it
should.

**Replace strategy, not merge (§22).** V1 deliberately does not attempt
a file-level diff/merge. For each source present in the package,
UNPACK's default `apply_mode="replace"` removes the entire local
destination directory and re-extracts the source's archive into it
wholesale, so the archive becomes the sole source of truth for that
source. This intentionally also removes anything PACK's rule profile
excluded on the way out (`.venv/`, `node_modules/`, build artifacts,
etc.) -- there is no manifest-carried exclusion list for UNPACK to
respect on the way back in, and a partial clear (only removing files
that *look* tracked) would be guessing. Because of that, `apply_mode`
is only ever safe to run against a source whose local ignored/generated
directories can be regenerated (a fresh `.venv`, a fresh
`node_modules`) -- exactly the kind of directory a sensible rule
profile excludes in the first place. A future version could add a
manifest-declared change-set (new/changed/deleted-per-file) per §19 to
avoid this tradeoff; V1's archive-is-authoritative approach is the
simpler, more reliable starting point the build plan calls for.

**Backup before apply, restore on failure (§22/§23).** Before touching a
single source directory, every source's current contents are copied
into a timestamped backup directory. If applying any source fails
partway through, everything applied so far is rolled back from that
backup and the original `BackupError`-wrapping exception is re-raised,
so a failed UNPACK is not distinguishable from a no-op UNPACK by
looking at the filesystem afterward.
"""

from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from app.core.errors import (
    FingerprintMismatchError,
    PackageError,
    UnpackError,
    WorkflowMismatchError,
)
from app.core.models import Manifest, Source, Workflow
from app.packaging.pack import MANIFEST_ARCNAME, PROTOCOL_DOCUMENT_ARCNAME, validate_package
from app.packaging.safety import assert_safe_archive_members
from app.workflows.fingerprint import compute_fingerprint
from app.workflows.manager import WorkflowManager

APPLY_MODE_REPLACE = "replace"


@dataclass
class SourceApplyResult:
    """What UNPACK did for a single source."""

    source_id: str
    destination: str
    files_written: int


@dataclass
class UnpackResult:
    """Summary of a completed UNPACK run."""

    workflow_id: str
    package_path: str
    backup_dir: str
    sources: list[SourceApplyResult] = field(default_factory=list)


def unpack_package(
    package_path: str | Path,
    workflow_manager: WorkflowManager,
    backup_root: str | Path,
    *,
    apply_mode: str = APPLY_MODE_REPLACE,
    allow_fingerprint_mismatch: bool = False,
) -> UnpackResult:
    """Run a full UNPACK of `package_path` and apply it to local sources.

    Raises before any filesystem write on: a structurally invalid package
    (`PackageError`/`UnsafeArchivePathError`), a workflow id in the
    package that doesn't exist locally (`WorkflowMismatchError`), a
    source id referenced by the manifest that the local workflow no
    longer has (`WorkflowMismatchError`), or a fingerprint mismatch
    (`FingerprintMismatchError`) unless `allow_fingerprint_mismatch=True`
    -- an explicit, caller-opted-into override for "I know the workflow
    changed since this package was built and I want to apply it anyway."

    `apply_mode` only supports `"replace"` today (§22); the parameter
    exists so a future merge mode can be added without changing the
    call signature.
    """
    if apply_mode != APPLY_MODE_REPLACE:
        raise UnpackError(f"Unsupported apply_mode: {apply_mode!r}")

    package_path = Path(package_path)
    manifest = _read_manifest(package_path)
    validate_package(package_path, manifest)

    workflow = _resolve_workflow(manifest, workflow_manager)
    _verify_fingerprint(workflow, manifest, allow_mismatch=allow_fingerprint_mismatch)

    destinations = _resolve_destinations(workflow, manifest)

    backup_root = Path(backup_root)
    backup_dir = _create_backup(workflow.id, manifest, destinations, backup_root)

    try:
        results = _apply_sources(package_path, manifest, destinations)
    except Exception as exc:
        _restore_backup(backup_dir, destinations)
        raise UnpackError(f"UNPACK failed and was rolled back: {exc}") from exc

    return UnpackResult(
        workflow_id=workflow.id,
        package_path=str(package_path),
        backup_dir=str(backup_dir),
        sources=results,
    )


# --- read + validate ---------------------------------------------------


def read_manifest(package_path: str | Path) -> Manifest:
    """Read and parse the manifest out of a package archive.

    Public (unlike the rest of this module's helpers) because it's the
    one piece `inspect`-style tooling (CLI §32, GUI §7) needs without
    wanting to resolve a workflow or apply anything — just "what's in
    this package?". Does not call `validate_package()`; callers that
    need structural guarantees beyond "the manifest itself parses"
    should call that separately.
    """
    package_path = Path(package_path)
    return _read_manifest(package_path)


def _read_manifest(package_path: Path) -> Manifest:
    if not package_path.exists():
        raise PackageError(f"Package does not exist: {package_path}")
    with zipfile.ZipFile(package_path) as zf:
        assert_safe_archive_members(zf.namelist())
        if MANIFEST_ARCNAME not in zf.namelist():
            raise PackageError(f"Package is missing {MANIFEST_ARCNAME!r}")
        data = json.loads(zf.read(MANIFEST_ARCNAME))
    return Manifest.from_dict(data)


# --- workflow resolution + fingerprint verification ---------------------


def _resolve_workflow(manifest: Manifest, workflow_manager: WorkflowManager) -> Workflow:
    try:
        workflow = workflow_manager.load(manifest.workflow.id)
    except Exception as exc:
        raise WorkflowMismatchError(
            f"Package references workflow {manifest.workflow.id!r}, "
            "which does not exist locally"
        ) from exc

    manifest_source_ids = {entry.id for entry in manifest.sources}
    local_source_ids = {source.id for source in workflow.sources}
    missing = manifest_source_ids - local_source_ids
    if missing:
        raise WorkflowMismatchError(
            f"Package references source id(s) {sorted(missing)!r} that no longer "
            f"exist in local workflow {workflow.id!r}"
        )
    return workflow


def _verify_fingerprint(workflow: Workflow, manifest: Manifest, *, allow_mismatch: bool) -> None:
    current = compute_fingerprint(workflow)
    if current != manifest.workflow.fingerprint and not allow_mismatch:
        raise FingerprintMismatchError(
            f"Local workflow {workflow.id!r} configuration has changed since this "
            "package was built (fingerprint mismatch). Re-pack against the current "
            "configuration, or pass allow_fingerprint_mismatch=True to apply anyway."
        )


# --- destination resolution ---------------------------------------------


def _resolve_destinations(workflow: Workflow, manifest: Manifest) -> dict[str, Source]:
    """Map each manifest source entry to its *local* destination Source.

    Destinations always come from local workflow configuration (§21) --
    never from the package/manifest, which carries no path information at
    all. This is what makes it safe to apply a package built (and
    fingerprinted) on a different machine.
    """
    return {entry.id: workflow.get_source(entry.id) for entry in manifest.sources}


# --- backup ---------------------------------------------------------------


def _create_backup(
    workflow_id: str, manifest: Manifest, destinations: dict[str, Source], backup_root: Path
) -> Path:
    stamp = manifest.package.created_at.replace(":", "").replace("-", "")
    backup_dir = backup_root / f"{workflow_id}-{manifest.package.sequence:03d}-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    for source_id, source in destinations.items():
        source_path = Path(source.path)
        dest = backup_dir / source_id
        if source_path.exists():
            shutil.copytree(source_path, dest)
        else:
            dest.mkdir(parents=True, exist_ok=True)
    return backup_dir


def _restore_backup(backup_dir: Path, destinations: dict[str, Source]) -> None:
    for source_id, source in destinations.items():
        backup_copy = backup_dir / source_id
        source_path = Path(source.path)
        if source_path.exists():
            shutil.rmtree(source_path)
        if backup_copy.exists() and any(backup_copy.iterdir()):
            shutil.copytree(backup_copy, source_path)
        else:
            source_path.mkdir(parents=True, exist_ok=True)


# --- apply ------------------------------------------------------------


def _apply_sources(
    package_path: Path, manifest: Manifest, destinations: dict[str, Source]
) -> list[SourceApplyResult]:
    results: list[SourceApplyResult] = []
    with zipfile.ZipFile(package_path) as parent_zip:
        for entry in manifest.sources:
            source = destinations[entry.id]
            source_path = Path(source.path)
            with parent_zip.open(entry.archive) as inner_bytes:
                inner_zip = zipfile.ZipFile(_bytesio(inner_bytes.read()))
                with inner_zip:
                    assert_safe_archive_members(inner_zip.namelist())
                    _clear_destination(source_path)
                    inner_zip.extractall(source_path)
                    written = len([n for n in inner_zip.namelist() if not n.endswith("/")])
            results.append(
                SourceApplyResult(
                    source_id=entry.id, destination=str(source_path), files_written=written
                )
            )
    return results


def _bytesio(data: bytes):
    import io

    return io.BytesIO(data)


def _clear_destination(source_path: Path) -> None:
    """Remove everything at `source_path` so the re-extracted archive is
    the sole source of truth for this apply (§22: replace, not merge).

    This is a full clear, not a selective one: it also removes whatever
    PACK's rule profile excluded going out (`.venv/`, `node_modules/`,
    etc.), since there's no exclusion list carried in the package for
    UNPACK to respect on the way back in. See the module docstring for
    why that's the accepted tradeoff for V1's replace-not-merge design,
    and why a backup is always taken first.
    """
    if source_path.exists():
        shutil.rmtree(source_path)
    source_path.mkdir(parents=True, exist_ok=True)
