import pytest

from app.core.errors import DuplicateIdError, InvalidIdError, ValidationError
from app.core.models import (
    DEFAULT_PROTOCOL,
    Artifact,
    Manifest,
    ManifestContextEntry,
    ManifestPackageInfo,
    ManifestProtocolRef,
    ManifestSourceEntry,
    ManifestWorkflowRef,
    Protocol,
    RuleProfile,
    Source,
    Workflow,
)


# --- Source -----------------------------------------------------------------


def test_source_round_trip():
    source = Source(id="backend", name="Backend", path="/tmp/backend", profile="django")
    data = source.to_dict()
    restored = Source.from_dict(data)
    assert restored == source


def test_source_rejects_invalid_id():
    with pytest.raises(InvalidIdError):
        Source(id="Backend Repo", name="Backend", path="/tmp/backend")


def test_source_rejects_empty_name():
    with pytest.raises(ValidationError):
        Source(id="backend", name="  ", path="/tmp/backend")


def test_source_identity_fields_excludes_path():
    source = Source(id="backend", name="Backend", path="/tmp/backend", profile="django")
    identity = source.identity_fields()
    assert "path" not in identity
    assert identity["id"] == "backend"
    assert identity["profile"] == "django"


# --- Artifact -----------------------------------------------------------------


def test_artifact_round_trip():
    artifact = Artifact(id="build-plan", name="Build Plan", path="/tmp/build-plan.md")
    restored = Artifact.from_dict(artifact.to_dict())
    assert restored == artifact


def test_artifact_default_category():
    artifact = Artifact(id="build-plan", name="Build Plan", path="/tmp/build-plan.md")
    assert artifact.category == "context"


# --- RuleProfile --------------------------------------------------------------


def test_rule_profile_round_trip():
    profile = RuleProfile(
        id="django", name="Django", description="Django exclusions", exclude=["venv/", "*.pyc"]
    )
    restored = RuleProfile.from_dict(profile.to_dict())
    assert restored == profile


def test_rule_profile_rejects_non_string_exclude_entries():
    with pytest.raises(ValidationError):
        RuleProfile(id="django", name="Django", exclude=["venv/", 123])  # type: ignore[list-item]


# --- Workflow -----------------------------------------------------------------


def _sample_workflow() -> Workflow:
    return Workflow(
        id="vontran-claude",
        name="Vontran → Claude",
        sources=[
            Source(id="backend", name="Backend", path="/tmp/backend", profile="django"),
            Source(id="web", name="Web", path="/tmp/web", profile="nextjs"),
        ],
        artifacts=[Artifact(id="build-plan", name="Build Plan", path="/tmp/build-plan.md")],
        last_sequence=16,
    )


def test_workflow_round_trip():
    workflow = _sample_workflow()
    restored = Workflow.from_dict(workflow.to_dict())
    assert restored == workflow


def test_workflow_rejects_duplicate_source_ids():
    with pytest.raises(DuplicateIdError):
        Workflow(
            id="dupe",
            name="Dupe",
            sources=[
                Source(id="backend", name="Backend", path="/tmp/a"),
                Source(id="backend", name="Backend Again", path="/tmp/b"),
            ],
        )


def test_workflow_rejects_duplicate_artifact_ids():
    with pytest.raises(DuplicateIdError):
        Workflow(
            id="dupe",
            name="Dupe",
            artifacts=[
                Artifact(id="plan", name="Plan", path="/tmp/a.md"),
                Artifact(id="plan", name="Plan Again", path="/tmp/b.md"),
            ],
        )


def test_workflow_rejects_negative_sequence():
    with pytest.raises(ValidationError):
        Workflow(id="vontran-claude", name="Vontran", last_sequence=-1)


def test_workflow_add_source_rejects_duplicate():
    workflow = _sample_workflow()
    with pytest.raises(DuplicateIdError):
        workflow.add_source(Source(id="backend", name="Backend Dupe", path="/tmp/other"))


def test_workflow_get_source_and_artifact():
    workflow = _sample_workflow()
    assert workflow.get_source("backend").name == "Backend"
    assert workflow.get_artifact("build-plan").name == "Build Plan"
    with pytest.raises(ValidationError):
        workflow.get_source("does-not-exist")


def test_workflow_package_dir_defaults_to_none():
    workflow = _sample_workflow()
    assert workflow.package_dir is None


def test_workflow_package_dir_round_trips():
    workflow = Workflow(id="w", name="W", package_dir="/tmp/my-packages")
    restored = Workflow.from_dict(workflow.to_dict())
    assert restored.package_dir == "/tmp/my-packages"


def test_workflow_from_dict_without_package_dir_key_defaults_to_none():
    # Old workflow JSON files (written before this field existed) have no
    # "package_dir" key at all -- from_dict must not choke on that.
    data = _sample_workflow().to_dict()
    del data["package_dir"]
    restored = Workflow.from_dict(data)
    assert restored.package_dir is None


def test_workflow_rejects_empty_string_package_dir():
    with pytest.raises(ValidationError):
        Workflow(id="w", name="W", package_dir="")


def test_workflow_package_dir_excluded_from_fingerprint():
    from app.workflows.fingerprint import compute_fingerprint

    base = Workflow(id="w", name="W", sources=[Source(id="s", name="S", path="/tmp/s")])
    with_dir = Workflow(
        id="w",
        name="W",
        sources=[Source(id="s", name="S", path="/tmp/s")],
        package_dir="/tmp/somewhere",
    )
    assert compute_fingerprint(base) == compute_fingerprint(with_dir)


# --- Protocol -----------------------------------------------------------------


def test_protocol_round_trip():
    protocol = Protocol(name="handoff", version="1.0", description="Handoff exchange protocol v1")
    restored = Protocol.from_dict(protocol.to_dict())
    assert restored == protocol


def test_protocol_rejects_empty_name():
    with pytest.raises(ValidationError):
        Protocol(name="  ", version="1.0")


def test_protocol_rejects_empty_version():
    with pytest.raises(ValidationError):
        Protocol(name="handoff", version="")


def test_protocol_as_manifest_ref():
    protocol = Protocol(name="handoff", version="1.0", description="ignored in the ref")
    ref = protocol.as_manifest_ref()
    assert ref == ManifestProtocolRef(name="handoff", version="1.0")
    # The ref is deliberately thinner than the full Protocol — no description.
    assert set(ref.to_dict().keys()) == {"name", "version"}


def test_default_protocol_is_handoff_1_0():
    assert DEFAULT_PROTOCOL.name == "handoff"
    assert DEFAULT_PROTOCOL.version == "1.0"


# --- Manifest -----------------------------------------------------------------


def _sample_manifest() -> Manifest:
    return Manifest(
        format="handoff",
        format_version=1,
        protocol=DEFAULT_PROTOCOL.as_manifest_ref(),
        workflow=ManifestWorkflowRef(
            id="vontran-claude", name="Vontran → Claude", fingerprint="sha256:abc123"
        ),
        package=ManifestPackageInfo(
            type="development_handoff", sequence=17, created_at="2026-08-22T00:00:00Z"
        ),
        sources=[ManifestSourceEntry(id="backend", name="Backend", archive="sources/backend.zip")],
        context=[
            ManifestContextEntry(
                id="build-plan", name="Build Plan", path="context/build-plan.md"
            )
        ],
    )


def test_manifest_round_trip():
    manifest = _sample_manifest()
    restored = Manifest.from_dict(manifest.to_dict())
    assert restored == manifest


def test_manifest_rejects_unsupported_format():
    with pytest.raises(ValidationError):
        Manifest(
            format="something-else",
            format_version=1,
            protocol=DEFAULT_PROTOCOL.as_manifest_ref(),
            workflow=ManifestWorkflowRef(id="x", name="X", fingerprint="sha256:abc"),
            package=ManifestPackageInfo(type="t", sequence=1, created_at="now"),
        )


def test_manifest_rejects_unsupported_version():
    with pytest.raises(ValidationError):
        Manifest(
            format="handoff",
            format_version=2,
            protocol=DEFAULT_PROTOCOL.as_manifest_ref(),
            workflow=ManifestWorkflowRef(id="x", name="X", fingerprint="sha256:abc"),
            package=ManifestPackageInfo(type="t", sequence=1, created_at="now"),
        )


def test_manifest_from_dict_missing_package_field_raises_validation_error():
    data = _sample_manifest().to_dict()
    del data["package"]
    with pytest.raises(ValidationError):
        Manifest.from_dict(data)


def test_manifest_from_dict_missing_protocol_field_raises_validation_error():
    data = _sample_manifest().to_dict()
    del data["protocol"]
    with pytest.raises(ValidationError):
        Manifest.from_dict(data)


def test_manifest_to_dict_includes_protocol_block():
    data = _sample_manifest().to_dict()
    assert data["protocol"] == {"name": "handoff", "version": "1.0"}


def test_manifest_never_contains_absolute_destination_paths_by_construction():
    # Structural guarantee: ManifestSourceEntry only has id/name/archive —
    # there is no field to smuggle a local destination path into.
    entry = ManifestSourceEntry(id="backend", name="Backend", archive="sources/backend.zip")
    assert set(entry.to_dict().keys()) == {"id", "name", "archive"}
