"""
Tests for app/ui/main_window.py (§33, Phase 7).

Run against a real (offscreen) QApplication via pytest-qt's `qtbot`
fixture -- these exercise the actual widget tree and actual engine
calls (`pack_workflow`, `unpack_package`, `read_manifest`), same as
test_cli.py does for the CLI. No packaging logic is mocked; only the
modal `QFileDialog` is stubbed, since a real file picker can't be
driven headlessly.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from app.core.models import Artifact, Source, Workflow
from app.ui.main_window import WorkflowDetailWindow, WorkflowListWindow
from app.workflows.manager import WorkflowManager

pytestqt = pytest.importorskip("pytestqt")


def _touch(path: Path, content: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


@pytest.fixture
def workflows_dir(tmp_path) -> Path:
    return tmp_path / "workflows"


@pytest.fixture
def profiles_dir() -> Path:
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
def manager(workflows_dir) -> WorkflowManager:
    return WorkflowManager(workflows_dir)


@pytest.fixture
def demo_workflow(manager, source_dir, artifact_path) -> Workflow:
    workflow = Workflow(
        id="demo",
        name="Demo Workflow",
        sources=[Source(id="backend", name="Backend", path=str(source_dir), profile="generic")],
        artifacts=[Artifact(id="plan", name="Plan", path=str(artifact_path))],
    )
    manager.create(workflow)
    return workflow


def _rewrite_source_archive(package_path: str, source_id: str, files: dict[str, str]) -> None:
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


# --- WorkflowListWindow ------------------------------------------------


def test_list_window_shows_configured_workflows(qtbot, manager, demo_workflow, profiles_dir):
    window = WorkflowListWindow(manager, profiles_dir)
    qtbot.addWidget(window)

    assert window.list_widget.count() == 1
    item = window.list_widget.item(0)
    assert "Demo Workflow" in item.text()


def test_list_window_shows_nothing_for_empty_workflow_store(qtbot, manager, profiles_dir):
    window = WorkflowListWindow(manager, profiles_dir)
    qtbot.addWidget(window)
    assert window.list_widget.count() == 0


def test_open_selected_with_no_selection_does_not_raise(qtbot, manager, demo_workflow, profiles_dir, monkeypatch):
    window = WorkflowListWindow(manager, profiles_dir)
    qtbot.addWidget(window)

    import app.ui.main_window as ui_mod

    infos = []
    monkeypatch.setattr(ui_mod.QMessageBox, "information", staticmethod(lambda *a, **k: infos.append(a)))

    window._open_selected()
    assert len(infos) == 1
    assert window._detail_window is None


def test_open_selected_opens_detail_window(qtbot, manager, demo_workflow, profiles_dir):
    window = WorkflowListWindow(manager, profiles_dir)
    qtbot.addWidget(window)

    window.list_widget.setCurrentRow(0)
    window._open_selected()

    assert window._detail_window is not None
    assert window._detail_window.workflow.id == "demo"


# --- WorkflowDetailWindow: rendering ----------------------------------


def test_detail_window_renders_sources_and_context(
    qtbot, manager, demo_workflow, profiles_dir
):
    detail = WorkflowDetailWindow(demo_workflow, manager, profiles_dir)
    qtbot.addWidget(detail)

    assert "Demo Workflow" in detail.windowTitle()
    # Both group boxes should be present with one checked, disabled item each.
    from PySide6.QtWidgets import QCheckBox

    checkboxes = detail.findChildren(QCheckBox)
    assert len(checkboxes) == 2
    names = {cb.text() for cb in checkboxes}
    assert names == {"Backend", "Plan"}
    for cb in checkboxes:
        assert cb.isChecked()
        assert not cb.isEnabled()  # status display, not a selector


def test_detail_window_shows_placeholder_for_no_artifacts(qtbot, manager, profiles_dir):
    workflow_without_artifacts = Workflow(
        id="empty",
        name="Empty",
        sources=[Source(id="s", name="S", path="/tmp")],  # at least one source required by model
        artifacts=[],
    )
    manager.create(workflow_without_artifacts)
    detail = WorkflowDetailWindow(workflow_without_artifacts, manager, profiles_dir)
    qtbot.addWidget(detail)

    from PySide6.QtWidgets import QLabel

    labels = [lbl.text() for lbl in detail.findChildren(QLabel)]
    assert "(none configured)" in labels


# --- WorkflowDetailWindow: PACK -----------------------------------------


def test_pack_button_calls_real_engine_and_updates_status(
    qtbot, manager, demo_workflow, profiles_dir, tmp_path, monkeypatch
):
    import app.ui.main_window as ui_mod

    output_dir = tmp_path / "packages"
    monkeypatch.setattr(ui_mod, "DEFAULT_PACKAGES_DIR", output_dir)

    detail = WorkflowDetailWindow(demo_workflow, manager, profiles_dir)
    qtbot.addWidget(detail)

    detail._pack()

    assert "Packed:" in detail.status_label.text()
    assert (output_dir / "demo-001.zip").exists()
    assert manager.load("demo").last_sequence == 1


def test_pack_button_uses_workflow_package_dir_over_gui_default(
    qtbot, manager, source_dir, artifact_path, profiles_dir, tmp_path, monkeypatch
):
    import app.ui.main_window as ui_mod

    gui_default_dir = tmp_path / "gui-default-packages"
    workflow_dir = tmp_path / "workflow-chosen-packages"
    monkeypatch.setattr(ui_mod, "DEFAULT_PACKAGES_DIR", gui_default_dir)

    workflow = Workflow(
        id="demo-custom-dir",
        name="Demo Custom Dir",
        sources=[Source(id="backend", name="Backend", path=str(source_dir), profile="generic")],
        package_dir=str(workflow_dir),
    )
    manager.create(workflow)

    detail = WorkflowDetailWindow(workflow, manager, profiles_dir)
    qtbot.addWidget(detail)
    detail._pack()

    assert (workflow_dir / "demo-custom-dir-001.zip").exists()
    assert not gui_default_dir.exists()


def test_pack_button_shows_error_dialog_on_failure(
    qtbot, manager, artifact_path, profiles_dir, tmp_path, monkeypatch
):
    broken = Workflow(
        id="broken",
        name="Broken",
        sources=[Source(id="s", name="S", path=str(tmp_path / "nope"))],
        artifacts=[],
    )
    manager.create(broken)

    import app.ui.main_window as ui_mod

    monkeypatch.setattr(ui_mod, "DEFAULT_PACKAGES_DIR", tmp_path / "packages")
    errors = []
    monkeypatch.setattr(ui_mod.QMessageBox, "critical", staticmethod(lambda *a, **k: errors.append(a)))

    detail = WorkflowDetailWindow(broken, manager, profiles_dir)
    qtbot.addWidget(detail)
    detail._pack()

    assert len(errors) == 1
    assert detail.status_label.text() == ""


# --- WorkflowDetailWindow: UNPACK ---------------------------------------


def test_unpack_button_applies_package_end_to_end(
    qtbot, manager, demo_workflow, profiles_dir, source_dir, tmp_path, monkeypatch
):
    import app.ui.main_window as ui_mod

    output_dir = tmp_path / "packages"
    backup_dir = tmp_path / "backups"
    monkeypatch.setattr(ui_mod, "DEFAULT_PACKAGES_DIR", output_dir)
    monkeypatch.setattr(ui_mod, "DEFAULT_BACKUPS_DIR", backup_dir)

    detail = WorkflowDetailWindow(demo_workflow, manager, profiles_dir)
    qtbot.addWidget(detail)
    detail._pack()

    package_path = str(output_dir / "demo-001.zip")
    _rewrite_source_archive(package_path, "backend", {"manage.py": "manage-v2-via-gui"})

    monkeypatch.setattr(
        ui_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (package_path, ""))
    )

    detail._unpack()

    assert "Unpacked." in detail.status_label.text()
    assert (source_dir / "manage.py").read_text() == "manage-v2-via-gui"


def test_unpack_button_cancelled_dialog_does_nothing(
    qtbot, manager, demo_workflow, profiles_dir, monkeypatch
):
    import app.ui.main_window as ui_mod

    monkeypatch.setattr(
        ui_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", ""))
    )

    detail = WorkflowDetailWindow(demo_workflow, manager, profiles_dir)
    qtbot.addWidget(detail)
    detail._unpack()

    assert detail.status_label.text() == ""


def test_unpack_button_warns_on_workflow_mismatch_and_applies_nothing(
    qtbot, manager, demo_workflow, profiles_dir, source_dir, tmp_path, monkeypatch
):
    import app.ui.main_window as ui_mod

    output_dir = tmp_path / "packages"
    monkeypatch.setattr(ui_mod, "DEFAULT_PACKAGES_DIR", output_dir)
    monkeypatch.setattr(ui_mod, "DEFAULT_BACKUPS_DIR", tmp_path / "backups")

    detail = WorkflowDetailWindow(demo_workflow, manager, profiles_dir)
    qtbot.addWidget(detail)
    detail._pack()
    package_path = str(output_dir / "demo-001.zip")

    other = Workflow(id="other", name="Other", sources=[Source(id="x", name="X", path=str(source_dir))])
    manager.create(other)
    other_detail = WorkflowDetailWindow(other, manager, profiles_dir)
    qtbot.addWidget(other_detail)

    monkeypatch.setattr(
        ui_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (package_path, ""))
    )
    warnings = []
    monkeypatch.setattr(ui_mod.QMessageBox, "warning", staticmethod(lambda *a, **k: warnings.append(a)))

    other_detail._unpack()

    assert len(warnings) == 1
    assert other_detail.status_label.text() == ""
    assert (source_dir / "manage.py").read_text() == "manage-v1"


def test_unpack_button_shows_error_dialog_for_malformed_package(
    qtbot, manager, demo_workflow, profiles_dir, tmp_path, monkeypatch
):
    import app.ui.main_window as ui_mod

    bogus = tmp_path / "bogus.zip"
    with zipfile.ZipFile(bogus, "w") as zf:
        zf.writestr("not-a-manifest.txt", "nope")

    monkeypatch.setattr(
        ui_mod.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(bogus), ""))
    )
    errors = []
    monkeypatch.setattr(ui_mod.QMessageBox, "critical", staticmethod(lambda *a, **k: errors.append(a)))

    detail = WorkflowDetailWindow(demo_workflow, manager, profiles_dir)
    qtbot.addWidget(detail)
    detail._unpack()

    assert len(errors) == 1
