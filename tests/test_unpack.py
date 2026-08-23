import json
import zipfile
from pathlib import Path

import pytest

from app.core.errors import FingerprintMismatchError, PackageError, WorkflowMismatchError
from app.core.models import Artifact, RuleProfile, Source, Workflow
from app.packaging.pack import pack_workflow
from app.packaging.unpack import unpack_package
from app.workflows.manager import WorkflowManager


def _touch(path: Path, content: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


GENERIC_PROFILE = RuleProfile(id="generic", name="Generic", exclude=[])
PROFILES = {"generic": GENERIC_PROFILE}


@pytest.fixture
def workflow_manager(tmp_path):
    return WorkflowManager(tmp_path / "workflows")


@pytest.fixture
def source_dir(tmp_path) -> Path:
    root = tmp_path / "backend"
    _touch(root / "manage.py", "manage-v1")
    _touch(root / "api" / "views.py", "views-v1")
    return root


@pytest.fixture
def build_plan_artifact(tmp_path) -> Path:
    path = tmp_path / "docs" / "build-plan.md"
    _touch(path, "# Build Plan")
    return path


def _make_workflow(source_dir, build_plan_artifact, **overrides) -> Workflow:
    defaults = dict(
        id="roundtrip",
        name="Roundtrip",
        sources=[Source(id="backend", name="Backend", path=str(source_dir), profile="generic")],
        artifacts=[Artifact(id="build-plan", name="Build Plan", path=str(build_plan_artifact))],
    )
    defaults.update(overrides)
    return Workflow(**defaults)


def _pack(workflow_manager, tmp_path):
    return pack_workflow("roundtrip", workflow_manager, PROFILES, tmp_path / "packages")


# --- happy path: full round trip -------------------------------------------


def test_unpack_applies_package_contents_to_source(
    workflow_manager, source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(source_dir, build_plan_artifact)
    workflow_manager.create(workflow)
    package = _pack(workflow_manager, tmp_path)

    # Simulate Claude having edited the returned archive: overwrite the
    # package's inner source archive with new content before unpacking.
    _rewrite_source_archive(package.path, "backend", {"manage.py": "manage-v2", "api/views.py": "views-v2", "api/new_file.py": "brand new"})

    result = unpack_package(package.path, workflow_manager, tmp_path / "backups")

    assert (source_dir / "manage.py").read_text() == "manage-v2"
    assert (source_dir / "api" / "views.py").read_text() == "views-v2"
    assert (source_dir / "api" / "new_file.py").read_text() == "brand new"
    assert result.sources[0].source_id == "backend"
    assert result.sources[0].files_written == 3


def test_unpack_deletes_local_files_not_present_in_archive(
    workflow_manager, source_dir, build_plan_artifact, tmp_path
):
    # A file present locally but absent from the returned archive should
    # be removed -- replace, not merge (§22).
    workflow = _make_workflow(source_dir, build_plan_artifact)
    workflow_manager.create(workflow)
    package = _pack(workflow_manager, tmp_path)

    _rewrite_source_archive(package.path, "backend", {"manage.py": "manage-v2"})

    unpack_package(package.path, workflow_manager, tmp_path / "backups")

    assert (source_dir / "manage.py").read_text() == "manage-v2"
    assert not (source_dir / "api" / "views.py").exists()


def test_unpack_creates_backup_of_prior_contents(
    workflow_manager, source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(source_dir, build_plan_artifact)
    workflow_manager.create(workflow)
    package = _pack(workflow_manager, tmp_path)
    _rewrite_source_archive(package.path, "backend", {"manage.py": "manage-v2"})

    result = unpack_package(package.path, workflow_manager, tmp_path / "backups")

    backup_manage = Path(result.backup_dir) / "backend" / "manage.py"
    assert backup_manage.read_text() == "manage-v1"


# --- fingerprint / workflow mismatch guards --------------------------------


def test_unpack_raises_on_fingerprint_mismatch(
    workflow_manager, source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(source_dir, build_plan_artifact)
    workflow_manager.create(workflow)
    package = _pack(workflow_manager, tmp_path)

    # Change the local workflow's configuration after packing.
    changed = workflow_manager.load("roundtrip")
    changed.sources[0].exclude.append("*.log")
    workflow_manager.save(changed)

    with pytest.raises(FingerprintMismatchError):
        unpack_package(package.path, workflow_manager, tmp_path / "backups")

    # Nothing should have been touched.
    assert (source_dir / "manage.py").read_text() == "manage-v1"


def test_unpack_allow_fingerprint_mismatch_overrides_the_guard(
    workflow_manager, source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(source_dir, build_plan_artifact)
    workflow_manager.create(workflow)
    package = _pack(workflow_manager, tmp_path)
    _rewrite_source_archive(package.path, "backend", {"manage.py": "manage-v2"})

    changed = workflow_manager.load("roundtrip")
    changed.sources[0].exclude.append("*.log")
    workflow_manager.save(changed)

    result = unpack_package(
        package.path, workflow_manager, tmp_path / "backups", allow_fingerprint_mismatch=True
    )
    assert result.sources[0].source_id == "backend"
    assert (source_dir / "manage.py").read_text() == "manage-v2"


def test_unpack_raises_on_unknown_workflow(
    workflow_manager, source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(source_dir, build_plan_artifact)
    workflow_manager.create(workflow)
    package = _pack(workflow_manager, tmp_path)

    empty_manager = WorkflowManager(tmp_path / "other-workflows")

    with pytest.raises(WorkflowMismatchError):
        unpack_package(package.path, empty_manager, tmp_path / "backups")


def test_unpack_raises_when_manifest_source_removed_locally(
    workflow_manager, source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(source_dir, build_plan_artifact)
    workflow_manager.create(workflow)
    package = _pack(workflow_manager, tmp_path)

    changed = workflow_manager.load("roundtrip")
    changed.sources = []
    changed.artifacts = []
    workflow_manager.save(changed)

    with pytest.raises(WorkflowMismatchError):
        unpack_package(package.path, workflow_manager, tmp_path / "backups")


# --- malformed / unsafe packages -------------------------------------------


def test_unpack_rejects_package_missing_manifest(workflow_manager, tmp_path):
    bogus = tmp_path / "bogus.zip"
    with zipfile.ZipFile(bogus, "w") as zf:
        zf.writestr("protocol/HANDOFF_PROTOCOL.md", "doc")

    with pytest.raises(PackageError):
        unpack_package(bogus, workflow_manager, tmp_path / "backups")


def test_unpack_rejects_unsafe_archive_member(workflow_manager, tmp_path):
    from app.core.errors import UnsafeArchivePathError
    from app.manifests.builder import build_manifest

    workflow = Workflow(id="w", name="W", sources=[Source(id="s", name="S", path="/tmp")])
    manifest = build_manifest(workflow, sequence=1)

    bogus = tmp_path / "bogus.zip"
    with zipfile.ZipFile(bogus, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest.to_dict()))
        zf.writestr("../../etc/passwd", "pwned")

    with pytest.raises(UnsafeArchivePathError):
        unpack_package(bogus, workflow_manager, tmp_path / "backups")


# --- rollback on simulated failure -----------------------------------------


def test_unpack_restores_backup_on_apply_failure(
    workflow_manager, source_dir, build_plan_artifact, tmp_path, monkeypatch
):
    workflow = _make_workflow(source_dir, build_plan_artifact)
    workflow_manager.create(workflow)
    package = _pack(workflow_manager, tmp_path)
    _rewrite_source_archive(package.path, "backend", {"manage.py": "manage-v2"})

    import app.packaging.unpack as unpack_mod

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated apply failure")

    monkeypatch.setattr(unpack_mod, "_apply_sources", _boom)

    from app.core.errors import UnpackError

    with pytest.raises(UnpackError):
        unpack_package(package.path, workflow_manager, tmp_path / "backups")

    # Original contents must be untouched since the failure happened
    # before any destructive write in this (mocked) run.
    assert (source_dir / "manage.py").read_text() == "manage-v1"
    assert (source_dir / "api" / "views.py").read_text() == "views-v1"


# --- helpers ----------------------------------------------------------------


def _rewrite_source_archive(package_path: str, source_id: str, files: dict[str, str]) -> None:
    """Rewrite `sources/{source_id}.zip` inside `package_path` with `files`,
    simulating Claude having modified the source and returned the package.
    """
    import io
    import shutil as _shutil

    package_path = Path(package_path)
    with zipfile.ZipFile(package_path) as zf:
        names = zf.namelist()
        data = {n: zf.read(n) for n in names}

    inner_buf = io.BytesIO()
    with zipfile.ZipFile(inner_buf, "w", zipfile.ZIP_DEFLATED) as inner_zip:
        for rel_path, content in files.items():
            inner_zip.writestr(rel_path, content)
    data[f"sources/{source_id}.zip"] = inner_buf.getvalue()

    tmp_path = package_path.with_suffix(".tmp.zip")
    with zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in data.items():
            zf.writestr(name, content)
    _shutil.move(str(tmp_path), str(package_path))
