"""
PySide6 GUI (§33, Phase 7).

Intentionally thin — a presentation layer over Phases 1-6, nothing more.
Two screens:

    WorkflowListWindow   -- list of workflows, [+ Create Workflow]
    WorkflowDetailWindow -- one workflow's sources/context, [PACK] /
                            [UNPACK RETURNED PACKAGE]

No dashboard, no analytics, no productivity chrome, and critically: no
packaging logic. Every button here calls straight into the same engine
functions the CLI (Phase 6) already calls -- `pack_workflow`,
`unpack_package`, `read_manifest`, `WorkflowManager` -- so a bug fixed
in one surface is fixed in both.

The source/context checkmarks on the detail screen are a status
display, not an interactive selector: PACK always includes every
source and artifact configured on the workflow (there is no
partial-pack concept anywhere in the engine, and inventing one here
would be exactly the "parallel packaging logic" the build plan
forbids). A greyed-out checkbox communicates "this is what's configured
to go out" without pretending the user can opt items out from this
screen.
"""

from __future__ import annotations

import sys
import traceback
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.errors import HandoffError
from app.core.models import Workflow
from app.packaging.pack import pack_workflow
from app.packaging.unpack import read_manifest, unpack_package
from app.rules.loader import ProfileLoader
from app.ui.workflow_editor import WorkflowEditorWindow
from app.workflows.manager import WorkflowManager

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_WORKFLOWS_DIR = REPO_ROOT / "workflows"
DEFAULT_PROFILES_DIR = REPO_ROOT / "profiles"
DEFAULT_PACKAGES_DIR = REPO_ROOT / "packages"
DEFAULT_BACKUPS_DIR = REPO_ROOT / "backups"


def _show_error(parent: QWidget, exc: Exception) -> None:
    QMessageBox.critical(parent, "Error", str(exc))


class WorkflowListWindow(QWidget):
    """Screen 1: list of workflows + Create Workflow."""

    def __init__(
        self,
        workflow_manager: WorkflowManager,
        profiles_dir: Path = DEFAULT_PROFILES_DIR,
    ) -> None:
        super().__init__()
        self.workflow_manager = workflow_manager
        self.profiles_dir = profiles_dir
        self.setWindowTitle("Handoff — Workflows")
        self.resize(420, 360)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Workflows"))

        self.list_widget = QListWidget()
        self.list_widget.itemDoubleClicked.connect(self._open_selected)
        layout.addWidget(self.list_widget)

        button_row = QHBoxLayout()
        open_button = QPushButton("Open")
        open_button.clicked.connect(self._open_selected)
        create_button = QPushButton("+ Create Workflow")
        create_button.clicked.connect(self._create_workflow_stub)
        button_row.addWidget(open_button)
        button_row.addWidget(create_button)
        layout.addLayout(button_row)

        self._detail_window: WorkflowDetailWindow | None = None
        self._editor_window: WorkflowEditorWindow | None = None
        self.refresh()

    def refresh(self) -> None:
        self.list_widget.clear()
        for workflow_id in self.workflow_manager.list_workflow_ids():
            workflow = self.workflow_manager.load(workflow_id)
            item = QListWidgetItem(f"{workflow.name}  ({workflow.id})")
            item.setData(Qt.ItemDataRole.UserRole, workflow.id)
            self.list_widget.addItem(item)

    def _open_selected(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            QMessageBox.information(self, "No selection", "Select a workflow first.")
            return
        workflow_id = item.data(Qt.ItemDataRole.UserRole)
        try:
            workflow = self.workflow_manager.load(workflow_id)
        except HandoffError as exc:
            _show_error(self, exc)
            return
        self._detail_window = WorkflowDetailWindow(
            workflow, self.workflow_manager, self.profiles_dir
        )
        self._detail_window.show()

    def _create_workflow_stub(self) -> None:
        self._editor_window = WorkflowEditorWindow(
            self.workflow_manager, self.profiles_dir, workflow=None, on_saved=lambda _wf: self.refresh()
        )
        self._editor_window.show()


class WorkflowDetailWindow(QWidget):
    """Screen 2: one workflow's sources/context + PACK / UNPACK."""

    def __init__(
        self,
        workflow: Workflow,
        workflow_manager: WorkflowManager,
        profiles_dir: Path = DEFAULT_PROFILES_DIR,
    ) -> None:
        super().__init__()
        self.workflow = workflow
        self.workflow_manager = workflow_manager
        self.profiles_dir = profiles_dir
        self.setWindowTitle(f"Handoff — {workflow.name}")
        self.resize(420, 400)

        layout = QVBoxLayout(self)
        self.name_label = QLabel(f"{workflow.name}")
        layout.addWidget(self.name_label)
        self.sequence_label = QLabel(f"last_sequence={workflow.last_sequence}")
        layout.addWidget(self.sequence_label)

        self.columns_layout = QHBoxLayout()
        self._populate_columns()
        layout.addLayout(self.columns_layout)

        self.status_label = QLabel("")
        layout.addWidget(self.status_label)

        edit_button = QPushButton("Edit Workflow")
        edit_button.clicked.connect(self._edit)
        layout.addWidget(edit_button)

        pack_button = QPushButton("PACK")
        pack_button.clicked.connect(self._pack)
        layout.addWidget(pack_button)

        unpack_button = QPushButton("UNPACK RETURNED PACKAGE")
        unpack_button.clicked.connect(self._unpack)
        layout.addWidget(unpack_button)

        self._editor_window: WorkflowEditorWindow | None = None

    def _populate_columns(self) -> None:
        while self.columns_layout.count():
            child = self.columns_layout.takeAt(0)
            widget = child.widget()
            if widget is not None:
                widget.deleteLater()
        self.columns_layout.addWidget(self._build_group("Sources", self.workflow.sources))
        self.columns_layout.addWidget(self._build_group("Context", self.workflow.artifacts))

    def _build_group(self, title: str, items: list) -> QGroupBox:
        group = QGroupBox(title)
        group_layout = QVBoxLayout(group)
        if not items:
            group_layout.addWidget(QLabel("(none configured)"))
        for item in items:
            checkbox = QCheckBox(item.name)
            checkbox.setChecked(True)
            checkbox.setEnabled(False)  # status display, not a selector — see module docstring
            group_layout.addWidget(checkbox)
        return group

    def _edit(self) -> None:
        self._editor_window = WorkflowEditorWindow(
            self.workflow_manager,
            self.profiles_dir,
            workflow=self.workflow,
            on_saved=self._on_workflow_saved,
        )
        self._editor_window.show()

    def _on_workflow_saved(self, workflow: Workflow) -> None:
        self.workflow = self.workflow_manager.load(workflow.id)
        self.setWindowTitle(f"Handoff — {self.workflow.name}")
        self.name_label.setText(self.workflow.name)
        self.sequence_label.setText(f"last_sequence={self.workflow.last_sequence}")
        self._populate_columns()
        self.status_label.setText(f"Saved {self.workflow.id!r}.")

    def _pack(self) -> None:
        # workflow.package_dir (set via Edit Workflow) wins when present;
        # otherwise fall back to the GUI's own default. This mirrors the
        # CLI's --output-dir vs DEFAULT_PACKAGES_DIR relationship — the
        # engine itself stays destination-agnostic either way.
        output_dir = self.workflow.package_dir or DEFAULT_PACKAGES_DIR
        try:
            profiles = ProfileLoader(self.profiles_dir).load_all()
            package = pack_workflow(
                self.workflow.id, self.workflow_manager, profiles, output_dir
            )
        except HandoffError as exc:
            _show_error(self, exc)
            return
        self.workflow = self.workflow_manager.load(self.workflow.id)
        self.sequence_label.setText(f"last_sequence={self.workflow.last_sequence}")
        self.status_label.setText(
            f"Packed: {package.path}  (sequence={package.manifest.package.sequence})"
        )

    def _unpack(self) -> None:
        package_path, _ = QFileDialog.getOpenFileName(
            self, "Select returned package", str(DEFAULT_PACKAGES_DIR), "Handoff packages (*.zip)"
        )
        if not package_path:
            return
        try:
            manifest = read_manifest(package_path)
            if manifest.workflow.id != self.workflow.id:
                QMessageBox.warning(
                    self,
                    "Workflow mismatch",
                    f"This package was built for workflow {manifest.workflow.id!r}, "
                    f"not {self.workflow.id!r}.",
                )
                return
            result = unpack_package(package_path, self.workflow_manager, DEFAULT_BACKUPS_DIR)
        except HandoffError as exc:
            _show_error(self, exc)
            return
        summary = ", ".join(f"{s.source_id}: {s.files_written} file(s)" for s in result.sources)
        self.status_label.setText(f"Unpacked. Backup: {result.backup_dir}. {summary}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    app = QApplication(argv)
    manager = WorkflowManager(DEFAULT_WORKFLOWS_DIR)
    window = WorkflowListWindow(manager)
    window.show()
    return app.exec()


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except Exception:
        traceback.print_exc()
        raise
