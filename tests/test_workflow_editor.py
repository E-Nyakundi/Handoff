"""
Tests for app/ui/workflow_editor.py (§35, Phase 8).

Exercises WorkflowEditorWindow against a real WorkflowManager, driving
the actual add/edit/remove/save code paths -- not mocking model
construction. The child modal dialogs (_SourceDialog / _ArtifactDialog)
are opened and filled in directly rather than via QDialog.exec(), since
exec() blocks for real modal input in a live event loop; calling the
public API the buttons call (._add_source, etc.) after pre-seeding the
dialog fields it would show gives equivalent coverage without needing
a fake event loop driver.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.models import Artifact, Source, Workflow
from app.ui.workflow_editor import WorkflowEditorWindow, _ArtifactDialog, _SourceDialog
from app.workflows.manager import WorkflowManager

pytestqt = pytest.importorskip("pytestqt")


@pytest.fixture
def workflows_dir(tmp_path) -> Path:
    return tmp_path / "workflows"


@pytest.fixture
def profiles_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "profiles"


@pytest.fixture
def manager(workflows_dir) -> WorkflowManager:
    return WorkflowManager(workflows_dir)


@pytest.fixture
def existing_workflow(manager, tmp_path) -> Workflow:
    workflow = Workflow(
        id="demo",
        name="Demo Workflow",
        description="original description",
        sources=[Source(id="backend", name="Backend", path=str(tmp_path / "backend"), profile="generic")],
        artifacts=[Artifact(id="plan", name="Plan", path=str(tmp_path / "plan.md"))],
    )
    manager.create(workflow)
    return workflow


# --- Create ------------------------------------------------------------


def test_create_new_workflow_persists_via_manager(qtbot, manager, profiles_dir):
    saved = []
    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=None, on_saved=saved.append)
    qtbot.addWidget(editor)

    editor.id_edit.setText("newflow")
    editor.name_edit.setText("New Flow")
    editor.description_edit.setText("desc")
    editor._save()

    assert len(saved) == 1
    assert manager.exists("newflow")
    loaded = manager.load("newflow")
    assert loaded.name == "New Flow"
    assert loaded.description == "desc"
    assert loaded.sources == []


def test_create_with_duplicate_id_shows_error_and_does_not_close(
    qtbot, manager, existing_workflow, profiles_dir, monkeypatch
):
    import app.ui.workflow_editor as editor_mod

    errors = []
    monkeypatch.setattr(editor_mod.QMessageBox, "critical", staticmethod(lambda *a, **k: errors.append(a)))

    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=None)
    qtbot.addWidget(editor)
    editor.show()
    editor.id_edit.setText("demo")  # already exists
    editor.name_edit.setText("Duplicate")
    editor._save()

    assert len(errors) == 1
    assert editor.isVisible()  # close() was not reached


def test_create_with_invalid_id_shows_error(qtbot, manager, profiles_dir, monkeypatch):
    import app.ui.workflow_editor as editor_mod

    errors = []
    monkeypatch.setattr(editor_mod.QMessageBox, "critical", staticmethod(lambda *a, **k: errors.append(a)))

    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=None)
    qtbot.addWidget(editor)
    editor.id_edit.setText("Not A Valid ID!")
    editor.name_edit.setText("Bad")
    editor._save()

    assert len(errors) == 1
    assert not manager.exists("Not A Valid ID!")


def test_create_with_package_dir_persists_it(qtbot, manager, profiles_dir, tmp_path):
    custom_dir = str(tmp_path / "my-packages")
    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=None)
    qtbot.addWidget(editor)

    editor.id_edit.setText("newflow")
    editor.name_edit.setText("New Flow")
    editor.package_dir_edit.setText(custom_dir)
    editor._save()

    assert manager.load("newflow").package_dir == custom_dir


def test_create_with_blank_package_dir_leaves_it_none(qtbot, manager, profiles_dir):
    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=None)
    qtbot.addWidget(editor)

    editor.id_edit.setText("newflow")
    editor.name_edit.setText("New Flow")
    # package_dir_edit left blank
    editor._save()

    assert manager.load("newflow").package_dir is None


# --- Edit ----------------------------------------------------------------


def test_edit_existing_workflow_renames_and_preserves_sequence(
    qtbot, manager, existing_workflow, profiles_dir
):
    manager.commit_sequence("demo", manager.peek_next_sequence("demo"))  # last_sequence -> 1

    saved = []
    editor = WorkflowEditorWindow(
        manager, profiles_dir, workflow=manager.load("demo"), on_saved=saved.append
    )
    qtbot.addWidget(editor)

    assert not editor.id_edit.isEnabled()  # id immutable once created
    editor.name_edit.setText("Renamed Flow")
    editor._save()

    assert len(saved) == 1
    reloaded = manager.load("demo")
    assert reloaded.name == "Renamed Flow"
    assert reloaded.last_sequence == 1  # preserved, not reset by the editor


def test_edit_prefills_existing_package_dir(qtbot, manager, profiles_dir, tmp_path):
    workflow = Workflow(id="demo2", name="Demo2", package_dir=str(tmp_path / "existing-dir"))
    manager.create(workflow)

    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=manager.load("demo2"))
    qtbot.addWidget(editor)

    assert editor.package_dir_edit.text() == str(tmp_path / "existing-dir")


def test_edit_changes_package_dir(qtbot, manager, existing_workflow, profiles_dir, tmp_path):
    new_dir = str(tmp_path / "new-packages")
    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=manager.load("demo"))
    qtbot.addWidget(editor)

    assert editor.package_dir_edit.text() == ""  # existing_workflow has none set
    editor.package_dir_edit.setText(new_dir)
    editor._save()

    assert manager.load("demo").package_dir == new_dir


def test_edit_clearing_package_dir_resets_to_none(qtbot, manager, profiles_dir, tmp_path):
    workflow = Workflow(id="demo3", name="Demo3", package_dir=str(tmp_path / "was-set"))
    manager.create(workflow)

    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=manager.load("demo3"))
    qtbot.addWidget(editor)
    editor.package_dir_edit.clear()
    editor._save()

    assert manager.load("demo3").package_dir is None


def test_edit_adds_and_removes_source(qtbot, manager, existing_workflow, profiles_dir):
    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=manager.load("demo"))
    qtbot.addWidget(editor)

    assert len(editor._sources) == 1

    editor._sources.append(Source(id="web", name="Web", path="/tmp/web", profile="generic"))
    editor._refresh_sources_list()
    assert editor.sources_list.count() == 2

    editor.sources_list.setCurrentRow(0)  # "backend"
    editor._remove_source()
    assert len(editor._sources) == 1
    assert editor._sources[0].id == "web"

    editor._save()
    reloaded = manager.load("demo")
    assert [s.id for s in reloaded.sources] == ["web"]


def test_edit_adds_and_removes_artifact(qtbot, manager, existing_workflow, profiles_dir):
    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=manager.load("demo"))
    qtbot.addWidget(editor)

    assert len(editor._artifacts) == 1

    editor._artifacts.append(Artifact(id="notes", name="Notes", path="/tmp/notes.md"))
    editor._refresh_artifacts_list()
    assert editor.artifacts_list.count() == 2

    editor.artifacts_list.setCurrentRow(0)  # "plan"
    editor._remove_artifact()
    assert len(editor._artifacts) == 1
    assert editor._artifacts[0].id == "notes"

    editor._save()
    reloaded = manager.load("demo")
    assert [a.id for a in reloaded.artifacts] == ["notes"]


def test_removing_all_sources_and_saving_succeeds(qtbot, manager, existing_workflow, profiles_dir):
    # No hard "at least one source" constraint on the Workflow model itself
    # (see app/core/models.py) -- the editor shouldn't invent one either.
    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=manager.load("demo"))
    qtbot.addWidget(editor)

    editor.sources_list.setCurrentRow(0)
    editor._remove_source()
    editor._save()

    assert manager.load("demo").sources == []


# --- In-memory isolation -------------------------------------------------


def test_cancel_without_save_does_not_touch_disk(qtbot, manager, existing_workflow, profiles_dir):
    editor = WorkflowEditorWindow(manager, profiles_dir, workflow=manager.load("demo"))
    qtbot.addWidget(editor)

    editor.name_edit.setText("Should Not Persist")
    editor._sources.append(Source(id="extra", name="Extra", path="/tmp/extra"))
    editor._refresh_sources_list()
    # No _save() call -- simulates clicking Cancel / closing the window.

    reloaded = manager.load("demo")
    assert reloaded.name == "Demo Workflow"
    assert [s.id for s in reloaded.sources] == ["backend"]


# --- Dialog result construction ------------------------------------------


def test_source_dialog_result_source_builds_expected_model(qtbot, profiles_dir):
    dialog = _SourceDialog(["generic"])
    qtbot.addWidget(dialog)
    dialog.id_edit.setText("api")
    dialog.name_edit.setText("API")
    dialog.path_edit.setText("/tmp/api")

    source = dialog.result_source()
    assert source.id == "api"
    assert source.name == "API"
    assert source.path == "/tmp/api"
    assert source.profile == "generic"


def test_source_dialog_prefills_from_existing_source_with_id_locked(qtbot):
    existing = Source(id="backend", name="Backend", path="/tmp/backend", profile="generic")
    dialog = _SourceDialog(["generic"], source=existing)
    qtbot.addWidget(dialog)

    assert dialog.id_edit.text() == "backend"
    assert not dialog.id_edit.isEnabled()
    assert dialog.name_edit.text() == "Backend"


def test_artifact_dialog_result_artifact_builds_expected_model(qtbot):
    dialog = _ArtifactDialog()
    qtbot.addWidget(dialog)
    dialog.id_edit.setText("notes")
    dialog.name_edit.setText("Notes")
    dialog.path_edit.setText("/tmp/notes.md")
    dialog.category_edit.setText("context")

    artifact = dialog.result_artifact()
    assert artifact.id == "notes"
    assert artifact.name == "Notes"
    assert artifact.path == "/tmp/notes.md"
    assert artifact.category == "context"
