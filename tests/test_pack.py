import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from app.core.errors import PackageError, SourceMissingError, ValidationError
from app.core.models import Artifact, RuleProfile, Source, Workflow
from app.packaging.pack import output_filename, pack_workflow, validate_package
from app.workflows.manager import WorkflowManager


def _touch(path: Path, content: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


@pytest.fixture
def django_source_dir(tmp_path) -> Path:
    root = tmp_path / "backend"
    _touch(root / "manage.py", "manage")
    _touch(root / "config" / "settings.py", "settings")
    _touch(root / "api" / "views.py", "views")
    _touch(root / "api" / "__pycache__" / "views.cpython-312.pyc", "bytecode")
    _touch(root / ".venv" / "lib" / "django" / "__init__.py", "venv")
    _touch(root / ".coverage", "coverage-data")
    return root


DJANGO_PROFILE = RuleProfile(
    id="django",
    name="Django",
    exclude=[".venv/", "__pycache__/", "*.pyc", ".coverage"],
)
GENERIC_PROFILE = RuleProfile(id="generic", name="Generic", exclude=[])
PROFILES = {"django": DJANGO_PROFILE, "generic": GENERIC_PROFILE}


def _hash_tree(root: Path) -> str:
    """Content+structure hash of every file under root, order-independent."""
    entries = []
    for path in sorted(root.rglob("*")):
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            entries.append(f"{rel}:{digest}")
    return hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()


@pytest.fixture
def workflow_manager(tmp_path):
    return WorkflowManager(tmp_path / "workflows")


@pytest.fixture
def build_plan_artifact(tmp_path) -> Path:
    path = tmp_path / "docs" / "build-plan.md"
    _touch(path, "# Build Plan\n\nSome content.")
    return path


def _make_workflow(django_source_dir, build_plan_artifact, **overrides) -> Workflow:
    defaults = dict(
        id="vontran-claude",
        name="Vontran -> Claude",
        sources=[
            Source(id="backend", name="Backend", path=str(django_source_dir), profile="django"),
        ],
        artifacts=[
            Artifact(id="build-plan", name="Build Plan", path=str(build_plan_artifact)),
        ],
    )
    defaults.update(overrides)
    return Workflow(**defaults)


# --- happy path -----------------------------------------------------------


def test_pack_produces_a_valid_package(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    package = pack_workflow(
        workflow.id, workflow_manager, PROFILES, tmp_path / "packages"
    )

    assert Path(package.path).exists()
    assert package.manifest.package.sequence == 1
    validate_package(package.path, package.manifest)  # should not raise


def test_pack_advances_sequence_on_success(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    assert workflow_manager.load(workflow.id).last_sequence == 1


def test_pack_second_run_increments_sequence_again(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    first = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")
    second = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    assert first.manifest.package.sequence == 1
    assert second.manifest.package.sequence == 2
    assert Path(first.path).name == "vontran-claude-001.zip"
    assert Path(second.path).name == "vontran-claude-002.zip"


def test_pack_sequence_matches_manifest_workflow_and_filename(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    # The §11 rule: the same sequence number must appear in three places
    # that never diverge.
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    package = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    updated_workflow = workflow_manager.load(workflow.id)
    assert package.manifest.package.sequence == updated_workflow.last_sequence
    assert Path(package.path).name == output_filename(workflow.id, updated_workflow.last_sequence)


# --- exclusions actually exclude ------------------------------------------


def test_pack_excludes_files_per_resolved_profile(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    package = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    with zipfile.ZipFile(package.path) as parent_zip:
        with parent_zip.open("sources/backend.zip") as inner_bytes:
            import io

            with zipfile.ZipFile(io.BytesIO(inner_bytes.read())) as inner_zip:
                names = set(inner_zip.namelist())

    assert "manage.py" in names
    assert "config/settings.py" in names
    assert "api/views.py" in names
    assert not any(n.startswith(".venv/") for n in names)
    assert not any(".pyc" in n for n in names)
    assert ".coverage" not in names


def test_pack_layers_custom_source_rules_on_top_of_profile(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    _touch(django_source_dir / "local.settings.json", "secret")
    workflow = _make_workflow(
        django_source_dir,
        build_plan_artifact,
        sources=[
            Source(
                id="backend",
                name="Backend",
                path=str(django_source_dir),
                profile="django",
                exclude=["local.settings.json"],
            )
        ],
    )
    workflow_manager.create(workflow)

    package = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    import io

    with zipfile.ZipFile(package.path) as parent_zip:
        with parent_zip.open("sources/backend.zip") as inner_bytes:
            with zipfile.ZipFile(io.BytesIO(inner_bytes.read())) as inner_zip:
                names = set(inner_zip.namelist())
    assert "local.settings.json" not in names
    assert "manage.py" in names


# --- context handling -------------------------------------------------------


def test_pack_includes_context_artifact(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    package = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    with zipfile.ZipFile(package.path) as zf:
        assert "context/build-plan.md" in zf.namelist()
        content = zf.read("context/build-plan.md").decode("utf-8")
    assert "Build Plan" in content


def test_pack_with_no_artifacts_omits_context_directory(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(django_source_dir, build_plan_artifact, artifacts=[])
    workflow_manager.create(workflow)

    package = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    with zipfile.ZipFile(package.path) as zf:
        assert not any(n.startswith("context/") for n in zf.namelist())


# --- manifest + protocol are present and valid ------------------------------


def test_pack_manifest_json_round_trips_inside_package(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    from app.core.models import Manifest

    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    package = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    with zipfile.ZipFile(package.path) as zf:
        data = json.loads(zf.read("manifest.json"))
    restored = Manifest.from_dict(data)
    assert restored == package.manifest


def test_pack_includes_protocol_document(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    package = pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    with zipfile.ZipFile(package.path) as zf:
        doc = zf.read("protocol/HANDOFF_PROTOCOL.md").decode("utf-8")
    assert doc.startswith("# Handoff Protocol")


# --- non-destructiveness ----------------------------------------------------


def test_pack_never_modifies_source_directory(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    before = _hash_tree(django_source_dir)
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    after = _hash_tree(django_source_dir)
    assert before == after


def test_pack_never_modifies_artifact_file(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    before = build_plan_artifact.read_bytes()
    workflow = _make_workflow(django_source_dir, build_plan_artifact)
    workflow_manager.create(workflow)

    pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    assert build_plan_artifact.read_bytes() == before


# --- failure handling: sequence must not advance ----------------------------


def test_pack_raises_and_leaves_sequence_unchanged_on_missing_source_path(
    workflow_manager, build_plan_artifact, tmp_path
):
    workflow = Workflow(
        id="broken",
        name="Broken",
        sources=[Source(id="backend", name="Backend", path=str(tmp_path / "nope"), profile="django")],
        artifacts=[Artifact(id="build-plan", name="Build Plan", path=str(build_plan_artifact))],
    )
    workflow_manager.create(workflow)

    with pytest.raises(SourceMissingError):
        pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    assert workflow_manager.load(workflow.id).last_sequence == 0


def test_pack_raises_and_leaves_sequence_unchanged_on_unknown_profile(
    workflow_manager, django_source_dir, build_plan_artifact, tmp_path
):
    workflow = _make_workflow(
        django_source_dir,
        build_plan_artifact,
        sources=[
            Source(id="backend", name="Backend", path=str(django_source_dir), profile="cobol")
        ],
    )
    workflow_manager.create(workflow)

    with pytest.raises(ValidationError):
        pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    assert workflow_manager.load(workflow.id).last_sequence == 0
    # No partial/corrupt package should be left behind.
    packages_dir = tmp_path / "packages"
    if packages_dir.exists():
        assert list(packages_dir.glob("*.zip")) == []


def test_pack_requires_at_least_one_source(workflow_manager, tmp_path):
    workflow = Workflow(id="empty", name="Empty", sources=[], artifacts=[])
    workflow_manager.create(workflow)

    with pytest.raises(ValidationError):
        pack_workflow(workflow.id, workflow_manager, PROFILES, tmp_path / "packages")

    assert workflow_manager.load(workflow.id).last_sequence == 0


# --- validate_package as a standalone check ---------------------------------


def test_validate_package_detects_missing_manifest(tmp_path):
    from app.manifests.builder import build_manifest

    bogus = tmp_path / "bogus.zip"
    with zipfile.ZipFile(bogus, "w") as zf:
        zf.writestr("protocol/HANDOFF_PROTOCOL.md", "doc")
        # manifest.json deliberately omitted

    manifest = build_manifest(
        Workflow(id="w", name="W", sources=[Source(id="s", name="S", path="/tmp")]),
        sequence=1,
    )
    with pytest.raises(PackageError):
        validate_package(bogus, manifest)


def test_validate_package_detects_missing_declared_source_archive(tmp_path):
    from app.manifests.builder import build_manifest

    workflow = Workflow(
        id="w", name="W", sources=[Source(id="backend", name="Backend", path="/tmp")]
    )
    manifest = build_manifest(workflow, sequence=1)

    bogus = tmp_path / "bogus.zip"
    with zipfile.ZipFile(bogus, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest.to_dict()))
        zf.writestr("protocol/HANDOFF_PROTOCOL.md", "doc")
        # sources/backend.zip deliberately omitted

    with pytest.raises(PackageError):
        validate_package(bogus, manifest)


def test_validate_package_rejects_unsafe_member_path(tmp_path):
    from app.manifests.builder import build_manifest

    workflow = Workflow(id="w", name="W", sources=[Source(id="s", name="S", path="/tmp")])
    manifest = build_manifest(workflow, sequence=1)

    from app.core.errors import UnsafeArchivePathError

    bogus = tmp_path / "bogus.zip"
    with zipfile.ZipFile(bogus, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest.to_dict()))
        zf.writestr("protocol/HANDOFF_PROTOCOL.md", "doc")
        zf.writestr("../../etc/passwd", "pwned")

    with pytest.raises(UnsafeArchivePathError):
        validate_package(bogus, manifest)
