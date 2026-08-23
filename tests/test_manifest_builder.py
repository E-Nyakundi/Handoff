import pytest

from app.core.models import Artifact, DEFAULT_PROTOCOL, Protocol, Source, Workflow
from app.manifests.builder import (
    build_manifest,
    build_manifest_for_workflow,
    context_entry_path,
    source_archive_name,
)
from app.workflows.fingerprint import compute_fingerprint
from app.workflows.manager import WorkflowManager


def _sample_workflow(**overrides) -> Workflow:
    defaults = dict(
        id="vontran-claude",
        name="Vontran → Claude",
        sources=[
            Source(id="backend", name="Backend", path="/tmp/backend", profile="django"),
            Source(id="web", name="Web", path="/tmp/web", profile="nextjs"),
        ],
        artifacts=[
            Artifact(id="build-plan", name="Build Plan", path="/tmp/docs/build-plan.md"),
        ],
        last_sequence=16,
    )
    defaults.update(overrides)
    return Workflow(**defaults)


# --- naming conventions -------------------------------------------------


def test_source_archive_name_uses_source_id():
    source = Source(id="backend", name="Backend", path="/tmp/backend")
    assert source_archive_name(source) == "sources/backend.zip"


def test_context_entry_path_uses_artifact_id_and_original_extension():
    artifact = Artifact(id="build-plan", name="Build Plan", path="/home/dev/docs/build-plan.md")
    assert context_entry_path(artifact) == "context/build-plan.md"


def test_context_entry_path_handles_backslash_paths():
    artifact = Artifact(id="notes", name="Notes", path="C:\\Users\\dev\\notes.pdf")
    assert context_entry_path(artifact) == "context/notes.pdf"


def test_context_entry_path_handles_no_extension():
    artifact = Artifact(id="readme", name="Readme", path="/tmp/README")
    assert context_entry_path(artifact) == "context/readme"


# --- build_manifest (pure) -----------------------------------------------


def test_build_manifest_basic_shape():
    workflow = _sample_workflow()
    manifest = build_manifest(workflow, sequence=17)

    assert manifest.format == "handoff"
    assert manifest.format_version == 1
    assert manifest.protocol.name == DEFAULT_PROTOCOL.name
    assert manifest.protocol.version == DEFAULT_PROTOCOL.version
    assert manifest.workflow.id == "vontran-claude"
    assert manifest.workflow.name == "Vontran → Claude"
    assert manifest.package.sequence == 17
    assert manifest.package.type == "development_handoff"
    assert len(manifest.sources) == 2
    assert len(manifest.context) == 1


def test_build_manifest_fingerprint_matches_workflow_fingerprint():
    workflow = _sample_workflow()
    manifest = build_manifest(workflow, sequence=1)
    assert manifest.workflow.fingerprint == compute_fingerprint(workflow)


def test_build_manifest_source_entries_match_naming_convention():
    workflow = _sample_workflow()
    manifest = build_manifest(workflow, sequence=1)
    by_id = {s.id: s for s in manifest.sources}
    assert by_id["backend"].archive == "sources/backend.zip"
    assert by_id["web"].archive == "sources/web.zip"


def test_build_manifest_context_entries_match_naming_convention():
    workflow = _sample_workflow()
    manifest = build_manifest(workflow, sequence=1)
    assert manifest.context[0].id == "build-plan"
    assert manifest.context[0].path == "context/build-plan.md"


def test_build_manifest_respects_custom_protocol():
    workflow = _sample_workflow()
    custom = Protocol(name="handoff", version="1.0", description="custom")
    manifest = build_manifest(workflow, sequence=1, protocol=custom)
    assert manifest.protocol.name == "handoff"
    assert manifest.protocol.version == "1.0"


def test_build_manifest_respects_explicit_created_at():
    workflow = _sample_workflow()
    manifest = build_manifest(workflow, sequence=1, created_at="2026-01-01T00:00:00Z")
    assert manifest.package.created_at == "2026-01-01T00:00:00Z"


def test_build_manifest_generates_created_at_when_omitted():
    workflow = _sample_workflow()
    manifest = build_manifest(workflow, sequence=1)
    assert manifest.package.created_at.endswith("Z")


def test_build_manifest_with_no_sources_or_artifacts():
    workflow = Workflow(id="empty", name="Empty")
    manifest = build_manifest(workflow, sequence=1)
    assert manifest.sources == []
    assert manifest.context == []


def test_build_manifest_round_trips_through_dict():
    workflow = _sample_workflow()
    manifest = build_manifest(workflow, sequence=1)
    from app.core.models import Manifest

    restored = Manifest.from_dict(manifest.to_dict())
    assert restored == manifest


def test_build_manifest_never_contains_a_destination_path():
    # ManifestSourceEntry/ManifestContextEntry structurally have no field
    # for a local filesystem path (§9/§21) -- confirm the builder doesn't
    # somehow smuggle one in via a workaround like stuffing it into `name`.
    workflow = _sample_workflow()
    manifest = build_manifest(workflow, sequence=1)
    for entry in manifest.sources:
        assert "/tmp/" not in entry.name
        assert "/tmp/" not in entry.archive
    for entry in manifest.context:
        assert "/tmp/" not in entry.name
        assert "/tmp/" not in entry.path


# --- build_manifest_for_workflow (wired to WorkflowManager) ---------------


def test_build_manifest_for_workflow_uses_peeked_sequence(tmp_path):
    manager = WorkflowManager(tmp_path / "workflows")
    workflow = _sample_workflow(last_sequence=16)
    manager.create(workflow)

    manifest = build_manifest_for_workflow(workflow.id, manager)
    assert manifest.package.sequence == 17
    assert manager.load(workflow.id).last_sequence == 16  # unchanged: peek is read-only


def test_build_manifest_for_workflow_matches_what_commit_sequence_will_record(tmp_path):
    manager = WorkflowManager(tmp_path / "workflows")
    workflow = _sample_workflow(last_sequence=16)
    manager.create(workflow)

    manifest = build_manifest_for_workflow(workflow.id, manager)
    updated = manager.commit_sequence(workflow.id, manifest.package.sequence)
    assert updated.last_sequence == manifest.package.sequence


def test_build_manifest_for_workflow_fingerprints_the_persisted_workflow(tmp_path):
    manager = WorkflowManager(tmp_path / "workflows")
    workflow = _sample_workflow()
    manager.create(workflow)

    manifest = build_manifest_for_workflow(workflow.id, manager)
    assert manifest.workflow.fingerprint == compute_fingerprint(manager.load(workflow.id))


def test_build_manifest_for_workflow_raises_for_unknown_workflow(tmp_path):
    from app.core.errors import WorkflowNotFoundError

    manager = WorkflowManager(tmp_path / "workflows")
    with pytest.raises(WorkflowNotFoundError):
        build_manifest_for_workflow("does-not-exist", manager)
