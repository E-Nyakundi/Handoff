import io
import json
import zipfile
from pathlib import Path

import pytest

from app.cli.main import main as cli_main
from app.core.models import Artifact, Source, Workflow
from app.workflows.manager import WorkflowManager


def _touch(path: Path, content: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


@pytest.fixture
def workflows_dir(tmp_path) -> Path:
    return tmp_path / "workflows"


@pytest.fixture
def profiles_dir() -> Path:
    # Reuse the real shipped profiles so the CLI is exercised against
    # actual production config, not a test double.
    return Path(__file__).resolve().parent.parent / "profiles"


@pytest.fixture
def source_dir(tmp_path) -> Path:
    root = tmp_path / "backend"
    _touch(root / "manage.py", "manage-v1")
    return root


@pytest.fixture
def artifact_path(tmp_path) -> Path:
    path = tmp_path / "docs" / "plan.md"
    _touch(path, "# Plan")
    return path


@pytest.fixture
def demo_workflow(workflows_dir, source_dir, artifact_path) -> Workflow:
    manager = WorkflowManager(workflows_dir)
    workflow = Workflow(
        id="demo",
        name="Demo",
        sources=[Source(id="backend", name="Backend", path=str(source_dir), profile="generic")],
        artifacts=[Artifact(id="plan", name="Plan", path=str(artifact_path))],
    )
    manager.create(workflow)
    return workflow


def _run(capsys, *args) -> tuple[int, str, str]:
    code = cli_main(list(args))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


# --- workflow validate -------------------------------------------------


def test_workflow_validate_succeeds_for_valid_workflow(
    capsys, workflows_dir, profiles_dir, demo_workflow
):
    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "workflow", "validate", "demo",
    )
    assert code == 0
    assert "is valid" in out
    assert "1 source(s), 1 artifact(s)" in out


def test_workflow_validate_fails_for_unknown_workflow(capsys, workflows_dir, profiles_dir):
    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "workflow", "validate", "nope",
    )
    assert code == 1
    assert "Error" in err


def test_workflow_validate_fails_when_source_path_missing(
    capsys, workflows_dir, profiles_dir, artifact_path
):
    manager = WorkflowManager(workflows_dir)
    manager.create(
        Workflow(
            id="broken",
            name="Broken",
            sources=[Source(id="s", name="S", path="/nope/nope/nope")],
            artifacts=[Artifact(id="plan", name="Plan", path=str(artifact_path))],
        )
    )
    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "workflow", "validate", "broken",
    )
    assert code == 1
    assert "Error" in err


# --- pack ----------------------------------------------------------------


def test_pack_produces_a_package_via_cli(
    capsys, workflows_dir, profiles_dir, demo_workflow, tmp_path
):
    output_dir = tmp_path / "packages"
    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "demo", "--output-dir", str(output_dir),
    )
    assert code == 0
    assert "Packed workflow 'demo'" in out
    assert "sequence=1" in out
    package_path = output_dir / "demo-001.zip"
    assert package_path.exists()


def test_pack_advances_sequence_using_the_real_workflow_manager(
    capsys, workflows_dir, profiles_dir, demo_workflow, tmp_path
):
    output_dir = tmp_path / "packages"
    _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "demo", "--output-dir", str(output_dir),
    )
    manager = WorkflowManager(workflows_dir)
    assert manager.load("demo").last_sequence == 1


def test_pack_uses_workflow_package_dir_when_no_output_dir_flag(
    capsys, workflows_dir, profiles_dir, source_dir, tmp_path
):
    workflow_dir = tmp_path / "workflow-chosen-packages"
    manager = WorkflowManager(workflows_dir)
    manager.create(
        Workflow(
            id="demo-custom",
            name="Demo Custom",
            sources=[Source(id="backend", name="Backend", path=str(source_dir), profile="generic")],
            package_dir=str(workflow_dir),
        )
    )

    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "demo-custom",
        # no --output-dir passed
    )

    assert code == 0
    assert (workflow_dir / "demo-custom-001.zip").exists()


def test_pack_output_dir_flag_overrides_workflow_package_dir(
    capsys, workflows_dir, profiles_dir, source_dir, tmp_path
):
    workflow_dir = tmp_path / "workflow-chosen-packages"
    explicit_dir = tmp_path / "explicit-cli-packages"
    manager = WorkflowManager(workflows_dir)
    manager.create(
        Workflow(
            id="demo-custom2",
            name="Demo Custom 2",
            sources=[Source(id="backend", name="Backend", path=str(source_dir), profile="generic")],
            package_dir=str(workflow_dir),
        )
    )

    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "demo-custom2", "--output-dir", str(explicit_dir),
    )

    assert code == 0
    assert (explicit_dir / "demo-custom2-001.zip").exists()
    assert not workflow_dir.exists()


def test_pack_reports_error_for_unknown_profile(
    capsys, workflows_dir, profiles_dir, source_dir, artifact_path, tmp_path
):
    manager = WorkflowManager(workflows_dir)
    manager.create(
        Workflow(
            id="badprofile",
            name="Bad Profile",
            sources=[Source(id="s", name="S", path=str(source_dir), profile="cobol")],
            artifacts=[Artifact(id="plan", name="Plan", path=str(artifact_path))],
        )
    )
    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "badprofile", "--output-dir", str(tmp_path / "packages"),
    )
    assert code == 1
    assert "Error" in err


# --- inspect ---------------------------------------------------------------


def test_inspect_prints_manifest_summary(
    capsys, workflows_dir, profiles_dir, demo_workflow, tmp_path
):
    output_dir = tmp_path / "packages"
    _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "demo", "--output-dir", str(output_dir),
    )

    code, out, err = _run(capsys, "inspect", str(output_dir / "demo-001.zip"))
    assert code == 0
    assert "workflow: demo (Demo)" in out
    assert "backend" in out
    assert "plan" in out
    assert "sources/backend.zip" in out


def test_inspect_reports_error_for_missing_package(capsys, tmp_path):
    code, out, err = _run(capsys, "inspect", str(tmp_path / "nope.zip"))
    assert code == 1
    assert "Error" in err


def test_inspect_does_not_require_a_workflow_manager(capsys, tmp_path):
    """inspect should work on a package alone -- no local workflow needed."""
    # Sanity: no --workflows-dir passed and no workflow store created;
    # inspect must not raise looking for one.
    from app.manifests.builder import build_manifest

    workflow = Workflow(id="w", name="W", sources=[Source(id="s", name="S", path="/tmp")])
    manifest = build_manifest(workflow, sequence=1)
    package_path = tmp_path / "standalone.zip"
    with zipfile.ZipFile(package_path, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest.to_dict()))

    code, out, err = _run(capsys, "inspect", str(package_path))
    assert code == 0
    assert "workflow: w (W)" in out


# --- unpack ----------------------------------------------------------------


def _rewrite_source_archive(package_path: Path, source_id: str, files: dict[str, str]) -> None:
    with zipfile.ZipFile(package_path) as zf:
        data = {n: zf.read(n) for n in zf.namelist()}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as inner:
        for rel_path, content in files.items():
            inner.writestr(rel_path, content)
    data[f"sources/{source_id}.zip"] = buf.getvalue()
    with zipfile.ZipFile(package_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in data.items():
            zf.writestr(name, content)


def test_unpack_applies_package_via_cli(
    capsys, workflows_dir, profiles_dir, demo_workflow, source_dir, tmp_path
):
    output_dir = tmp_path / "packages"
    _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "demo", "--output-dir", str(output_dir),
    )
    package_path = output_dir / "demo-001.zip"
    _rewrite_source_archive(package_path, "backend", {"manage.py": "manage-v2-from-claude"})

    backup_dir = tmp_path / "backups"
    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir),
        "unpack", str(package_path), "--backup-dir", str(backup_dir),
    )
    assert code == 0
    assert "Unpacked" in out
    assert "backend: 1 file(s)" in out
    assert (source_dir / "manage.py").read_text() == "manage-v2-from-claude"


def test_unpack_fingerprint_mismatch_reports_error_and_leaves_source_untouched(
    capsys, workflows_dir, profiles_dir, demo_workflow, source_dir, tmp_path
):
    output_dir = tmp_path / "packages"
    _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "demo", "--output-dir", str(output_dir),
    )
    package_path = output_dir / "demo-001.zip"

    manager = WorkflowManager(workflows_dir)
    changed = manager.load("demo")
    changed.sources[0].exclude.append("*.log")
    manager.save(changed)

    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir),
        "unpack", str(package_path), "--backup-dir", str(tmp_path / "backups"),
    )
    assert code == 1
    assert "Error" in err
    assert (source_dir / "manage.py").read_text() == "manage-v1"


def test_unpack_allow_fingerprint_mismatch_flag_overrides_guard(
    capsys, workflows_dir, profiles_dir, demo_workflow, source_dir, tmp_path
):
    output_dir = tmp_path / "packages"
    _run(
        capsys, "--workflows-dir", str(workflows_dir), "--profiles-dir", str(profiles_dir),
        "pack", "demo", "--output-dir", str(output_dir),
    )
    package_path = output_dir / "demo-001.zip"
    _rewrite_source_archive(package_path, "backend", {"manage.py": "manage-v2"})

    manager = WorkflowManager(workflows_dir)
    changed = manager.load("demo")
    changed.sources[0].exclude.append("*.log")
    manager.save(changed)

    code, out, err = _run(
        capsys, "--workflows-dir", str(workflows_dir),
        "unpack", str(package_path), "--backup-dir", str(tmp_path / "backups"),
        "--allow-fingerprint-mismatch",
    )
    assert code == 0
    assert (source_dir / "manage.py").read_text() == "manage-v2"


# --- top-level entry point ---------------------------------------------


def test_no_command_prints_help_and_returns_nonzero(capsys):
    with pytest.raises(SystemExit) as exc_info:
        cli_main([])
    # argparse exits with code 2 for missing required subcommand.
    assert exc_info.value.code == 2
