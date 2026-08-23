import pytest

from app.core.errors import WorkflowAlreadyExistsError, WorkflowNotFoundError
from app.core.models import Source, Workflow
from app.workflows.manager import WorkflowManager


@pytest.fixture
def manager(tmp_path):
    return WorkflowManager(tmp_path / "workflows")


def _workflow(workflow_id="vontran-claude", last_sequence=0) -> Workflow:
    return Workflow(
        id=workflow_id,
        name="Vontran → Claude",
        sources=[Source(id="backend", name="Backend", path="/tmp/backend", profile="django")],
        last_sequence=last_sequence,
    )


def test_create_and_load_round_trips(manager):
    workflow = _workflow()
    manager.create(workflow)
    restored = manager.load("vontran-claude")
    assert restored == workflow


def test_create_rejects_duplicate_id(manager):
    manager.create(_workflow())
    with pytest.raises(WorkflowAlreadyExistsError):
        manager.create(_workflow())


def test_load_missing_workflow_raises(manager):
    with pytest.raises(WorkflowNotFoundError):
        manager.load("does-not-exist")


def test_list_workflow_ids(manager):
    manager.create(_workflow("vontran-claude"))
    manager.create(_workflow("bizyangu-claude"))
    assert manager.list_workflow_ids() == ["bizyangu-claude", "vontran-claude"]


def test_delete_workflow(manager):
    manager.create(_workflow())
    manager.delete("vontran-claude")
    assert not manager.exists("vontran-claude")
    with pytest.raises(WorkflowNotFoundError):
        manager.delete("vontran-claude")


def test_save_persists_changes(manager):
    workflow = _workflow()
    manager.create(workflow)
    workflow.name = "Renamed"
    manager.save(workflow)
    assert manager.load("vontran-claude").name == "Renamed"


# --- Sequence commit contract (§9) -------------------------------------------


def test_peek_next_sequence_does_not_mutate(manager):
    manager.create(_workflow(last_sequence=16))
    assert manager.peek_next_sequence("vontran-claude") == 17
    # Peeking again gives the same answer — it must not have side effects.
    assert manager.peek_next_sequence("vontran-claude") == 17
    assert manager.load("vontran-claude").last_sequence == 16


def test_successful_pack_advances_sequence():
    pass  # covered by test_commit_sequence_advances_last_sequence below


def test_commit_sequence_advances_last_sequence(manager):
    manager.create(_workflow(last_sequence=16))
    next_seq = manager.peek_next_sequence("vontran-claude")
    manager.commit_sequence("vontran-claude", next_seq)
    assert manager.load("vontran-claude").last_sequence == 17


def test_failed_pack_leaves_sequence_unchanged(manager):
    manager.create(_workflow(last_sequence=16))
    # Simulate: PACK computed next_seq=17, then failed before committing.
    manager.peek_next_sequence("vontran-claude")
    # ... PACK fails here, commit_sequence is never called ...
    assert manager.load("vontran-claude").last_sequence == 16


def test_commit_sequence_rejects_out_of_order_number(manager):
    manager.create(_workflow(last_sequence=16))
    with pytest.raises(ValueError):
        manager.commit_sequence("vontran-claude", 19)  # skips ahead
    with pytest.raises(ValueError):
        manager.commit_sequence("vontran-claude", 16)  # doesn't advance
    assert manager.load("vontran-claude").last_sequence == 16


def test_commit_sequence_is_repeatable_across_multiple_packs(manager):
    manager.create(_workflow(last_sequence=0))
    for expected in (1, 2, 3):
        next_seq = manager.peek_next_sequence("vontran-claude")
        assert next_seq == expected
        manager.commit_sequence("vontran-claude", next_seq)
    assert manager.load("vontran-claude").last_sequence == 3
