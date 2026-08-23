from app.core.models import Artifact, Source, Workflow
from app.workflows.fingerprint import compute_fingerprint, fingerprint_matches


def _workflow(**overrides) -> Workflow:
    defaults = dict(
        id="vontran-claude",
        name="Vontran → Claude",
        sources=[
            Source(id="backend", name="Backend", path="/tmp/backend", profile="django"),
            Source(id="web", name="Web", path="/tmp/web", profile="nextjs"),
        ],
        artifacts=[Artifact(id="build-plan", name="Build Plan", path="/tmp/build-plan.md")],
    )
    defaults.update(overrides)
    return Workflow(**defaults)


def test_fingerprint_is_deterministic():
    w1 = _workflow()
    w2 = _workflow()
    assert compute_fingerprint(w1) == compute_fingerprint(w2)


def test_fingerprint_is_order_independent():
    w1 = _workflow()
    w2 = _workflow(
        sources=[
            Source(id="web", name="Web", path="/tmp/web", profile="nextjs"),
            Source(id="backend", name="Backend", path="/tmp/backend", profile="django"),
        ]
    )
    assert compute_fingerprint(w1) == compute_fingerprint(w2)


def test_fingerprint_ignores_source_path_changes():
    w1 = _workflow()
    w2 = _workflow(
        sources=[
            Source(id="backend", name="Backend", path="/completely/different/path", profile="django"),
            Source(id="web", name="Web", path="/tmp/web", profile="nextjs"),
        ]
    )
    assert compute_fingerprint(w1) == compute_fingerprint(w2)


def test_fingerprint_ignores_workflow_name_and_last_sequence():
    w1 = _workflow()
    w2 = _workflow(name="Renamed Workflow", last_sequence=99)
    assert compute_fingerprint(w1) == compute_fingerprint(w2)


def test_fingerprint_changes_when_source_profile_changes():
    w1 = _workflow()
    w2 = _workflow(
        sources=[
            Source(id="backend", name="Backend", path="/tmp/backend", profile="generic"),
            Source(id="web", name="Web", path="/tmp/web", profile="nextjs"),
        ]
    )
    assert compute_fingerprint(w1) != compute_fingerprint(w2)


def test_fingerprint_changes_when_source_added():
    w1 = _workflow()
    w2 = _workflow(
        sources=[
            Source(id="backend", name="Backend", path="/tmp/backend", profile="django"),
            Source(id="web", name="Web", path="/tmp/web", profile="nextjs"),
            Source(id="mobile", name="Mobile", path="/tmp/mobile", profile="flutter"),
        ]
    )
    assert compute_fingerprint(w1) != compute_fingerprint(w2)


def test_fingerprint_changes_when_custom_exclusion_rules_change():
    w1 = _workflow()
    w2 = _workflow(
        sources=[
            Source(
                id="backend",
                name="Backend",
                path="/tmp/backend",
                profile="django",
                exclude=["local.settings.json"],
            ),
            Source(id="web", name="Web", path="/tmp/web", profile="nextjs"),
        ]
    )
    assert compute_fingerprint(w1) != compute_fingerprint(w2)


def test_fingerprint_changes_when_artifact_added():
    w1 = _workflow()
    w2 = _workflow(
        artifacts=[
            Artifact(id="build-plan", name="Build Plan", path="/tmp/build-plan.md"),
            Artifact(id="previous-session", name="Previous Session", path="/tmp/prev.pdf"),
        ]
    )
    assert compute_fingerprint(w1) != compute_fingerprint(w2)


def test_fingerprint_format_is_self_describing():
    fp = compute_fingerprint(_workflow())
    assert fp.startswith("sha256:")
    assert len(fp.split(":", 1)[1]) == 64  # hex digest length for sha256


def test_fingerprint_matches_helper():
    w = _workflow()
    fp = compute_fingerprint(w)
    assert fingerprint_matches(w, fp)
    assert not fingerprint_matches(w, "sha256:" + "0" * 64)
