"""
PySide6 workflow editor (§35, Phase 8).

Adds one screen: WorkflowEditorWindow, used for both "+ Create Workflow"
(no existing workflow) and "Edit" (an existing workflow passed in). It
builds/mutates a plain `Workflow` model in memory and persists it with
`WorkflowManager.create()` / `WorkflowManager.save()` -- the exact same
calls a hand-edited workflows/*.json file would go through. No new
engine logic: this screen is a form in front of models/manager that
already existed before this phase.

Deliberately out of scope, same as the rest of the GUI (§33's "thin
presentation layer" principle): rule-profile authoring (profiles are
still profiles/*.json, edited by hand or shipped by Handoff itself),
and any kind of drag/drop or nested source discovery -- adding a
source or artifact is "pick a path, give it a name," nothing smarter.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.errors import HandoffError
from app.core.models import Artifact, Source, Workflow
from app.rules.loader import ProfileLoader
from app.workflows.manager import WorkflowManager


def _show_error(parent: QWidget, exc: Exception) -> None:
    QMessageBox.critical(parent, "Error", str(exc))


class _SourceDialog(QDialog):
    """Modal form for adding/editing one Source."""

    def __init__(self, profile_ids: list[str], source: Source | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Source" if source else "Add Source")
        self._editing_id = source.id if source else None

        layout = QFormLayout(self)

        self.id_edit = QLineEdit(source.id if source else "")
        self.id_edit.setEnabled(source is None)  # id is immutable once created
        layout.addRow("ID:", self.id_edit)

        self.name_edit = QLineEdit(source.name if source else "")
        layout.addRow("Name:", self.name_edit)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit(source.path if source else "")
        browse_button = QPushButton("Browse…")
        browse_button.clicked.connect(self._browse)
        path_row.addWidget(self.path_edit)
        path_row.addWidget(browse_button)
        layout.addRow("Path:", path_row)

        self.profile_combo = QComboBox()
        self.profile_combo.addItems(profile_ids)
        if source and source.profile in profile_ids:
            self.profile_combo.setCurrentText(source.profile)
        layout.addRow("Profile:", self.profile_combo)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _browse(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Select source directory")
        if directory:
            self.path_edit.setText(directory)

    def result_source(self) -> Source:
        return Source(
            id=self.id_edit.text().strip(),
            name=self.name_edit.text().strip(),
            path=self.path_edit.text().strip(),
            profile=self.profile_combo.currentText(),
        )


class _ArtifactDialog(QDialog):
    """Modal form for adding/editing one Artifact."""

    def __init__(self, artifact: Artifact | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Edit Context Item" if artifact else "Add Context Item")

        layout = QFormLayout(self)

        self.id_edit = QLineEdit(artifact.id if artifact else "")
        self.id_edit.setEnabled(artifact is None)
        layout.addRow("ID:", self.id_edit)

        self.name_edit = QLineEdit(artifact.name if artifact else "")
        layout.addRow("Name:", self.name_edit)

        path_row = QHBoxLayout()
        self.path_edit = QLineEdit(artifact.path if artifact else "")
        browse_button = QPushButton("Browse…")
        browse_button.clicked.connect(self._browse)
        path_row.addWidget(self.path_edit)
        path_row.addWidget(browse_button)
        layout.addRow("Path:", path_row)

        self.category_edit = QLineEdit(artifact.category if artifact else "context")
        layout.addRow("Category:", self.category_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Select context file")
        if path:
            self.path_edit.setText(path)

    def result_artifact(self) -> Artifact:
        return Artifact(
            id=self.id_edit.text().strip(),
            name=self.name_edit.text().strip(),
            path=self.path_edit.text().strip(),
            category=self.category_edit.text().strip() or "context",
        )


class WorkflowEditorWindow(QWidget):
    """Create-or-edit screen for a Workflow's identity, sources, and context.

    Pass `workflow=None` for "+ Create Workflow"; pass an existing
    `Workflow` to edit it in place. Either way, nothing is written to
    disk until Save is clicked -- edits are held on an in-memory copy
    so a cancelled dialog never touches workflows/*.json.
    """

    def __init__(
        self,
        workflow_manager: WorkflowManager,
        profiles_dir: Path,
        workflow: Workflow | None = None,
        on_saved=None,
    ) -> None:
        super().__init__()
        self.workflow_manager = workflow_manager
        self.profiles_dir = profiles_dir
        self._is_new = workflow is None
        self._on_saved = on_saved

        # Work on an in-memory copy so Cancel / a failed Save never
        # mutates anything the caller is still holding a reference to.
        self._sources: list[Source] = list(workflow.sources) if workflow else []
        self._artifacts: list[Artifact] = list(workflow.artifacts) if workflow else []

        self.setWindowTitle("Create Workflow" if self._is_new else f"Edit — {workflow.name}")
        self.resize(480, 480)

        layout = QVBoxLayout(self)

        identity_form = QFormLayout()
        self.id_edit = QLineEdit(workflow.id if workflow else "")
        self.id_edit.setEnabled(self._is_new)  # id is immutable once created
        identity_form.addRow("ID:", self.id_edit)
        self.name_edit = QLineEdit(workflow.name if workflow else "")
        identity_form.addRow("Name:", self.name_edit)
        self.description_edit = QLineEdit(workflow.description if workflow else "")
        identity_form.addRow("Description:", self.description_edit)

        package_dir_row = QHBoxLayout()
        self.package_dir_edit = QLineEdit(
            (workflow.package_dir if workflow and workflow.package_dir else "")
        )
        self.package_dir_edit.setPlaceholderText("(default: repo's packages/ folder)")
        package_dir_browse = QPushButton("Browse…")
        package_dir_browse.clicked.connect(self._browse_package_dir)
        package_dir_row.addWidget(self.package_dir_edit)
        package_dir_row.addWidget(package_dir_browse)
        identity_form.addRow("Pack to:", package_dir_row)

        layout.addLayout(identity_form)

        columns = QHBoxLayout()
        columns.addWidget(self._build_sources_group())
        columns.addWidget(self._build_artifacts_group())
        layout.addLayout(columns)

        self.status_label = QLabel("")
        layout.addWidget(self.status_label)

        button_row = QHBoxLayout()
        save_button = QPushButton("Save")
        save_button.clicked.connect(self._save)
        cancel_button = QPushButton("Cancel")
        cancel_button.clicked.connect(self.close)
        button_row.addWidget(save_button)
        button_row.addWidget(cancel_button)
        layout.addLayout(button_row)

        self._refresh_sources_list()
        self._refresh_artifacts_list()

    def _browse_package_dir(self) -> None:
        directory = QFileDialog.getExistingDirectory(self, "Select folder to pack into")
        if directory:
            self.package_dir_edit.setText(directory)

    # -- Sources ------------------------------------------------------

    def _build_sources_group(self) -> QGroupBox:
        group = QGroupBox("Sources")
        group_layout = QVBoxLayout(group)
        self.sources_list = QListWidget()
        self.sources_list.itemDoubleClicked.connect(self._edit_source)
        group_layout.addWidget(self.sources_list)

        row = QHBoxLayout()
        add_button = QPushButton("+ Add")
        add_button.clicked.connect(self._add_source)
        remove_button = QPushButton("Remove")
        remove_button.clicked.connect(self._remove_source)
        row.addWidget(add_button)
        row.addWidget(remove_button)
        group_layout.addLayout(row)
        return group

    def _refresh_sources_list(self) -> None:
        self.sources_list.clear()
        for source in self._sources:
            item = QListWidgetItem(f"{source.name}  ({source.path})")
            item.setData(256, source.id)  # Qt.ItemDataRole.UserRole == 256
            self.sources_list.addItem(item)

    def _profile_ids(self) -> list[str]:
        try:
            return ProfileLoader(self.profiles_dir).list_profile_ids() or ["generic"]
        except HandoffError:
            return ["generic"]

    def _add_source(self) -> None:
        dialog = _SourceDialog(self._profile_ids(), parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            new_source = dialog.result_source()
        except HandoffError as exc:
            _show_error(self, exc)
            return
        if any(s.id == new_source.id for s in self._sources):
            _show_error(self, HandoffError(f"Source id {new_source.id!r} already used in this workflow."))
            return
        self._sources.append(new_source)
        self._refresh_sources_list()

    def _edit_source(self) -> None:
        item = self.sources_list.currentItem()
        if item is None:
            return
        source_id = item.data(256)
        existing = next(s for s in self._sources if s.id == source_id)
        dialog = _SourceDialog(self._profile_ids(), source=existing, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            updated = dialog.result_source()
        except HandoffError as exc:
            _show_error(self, exc)
            return
        index = self._sources.index(existing)
        self._sources[index] = updated
        self._refresh_sources_list()

    def _remove_source(self) -> None:
        item = self.sources_list.currentItem()
        if item is None:
            return
        source_id = item.data(256)
        self._sources = [s for s in self._sources if s.id != source_id]
        self._refresh_sources_list()

    # -- Artifacts ------------------------------------------------------

    def _build_artifacts_group(self) -> QGroupBox:
        group = QGroupBox("Context")
        group_layout = QVBoxLayout(group)
        self.artifacts_list = QListWidget()
        self.artifacts_list.itemDoubleClicked.connect(self._edit_artifact)
        group_layout.addWidget(self.artifacts_list)

        row = QHBoxLayout()
        add_button = QPushButton("+ Add")
        add_button.clicked.connect(self._add_artifact)
        remove_button = QPushButton("Remove")
        remove_button.clicked.connect(self._remove_artifact)
        row.addWidget(add_button)
        row.addWidget(remove_button)
        group_layout.addLayout(row)
        return group

    def _refresh_artifacts_list(self) -> None:
        self.artifacts_list.clear()
        for artifact in self._artifacts:
            item = QListWidgetItem(f"{artifact.name}  ({artifact.path})")
            item.setData(256, artifact.id)
            self.artifacts_list.addItem(item)

    def _add_artifact(self) -> None:
        dialog = _ArtifactDialog(parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            new_artifact = dialog.result_artifact()
        except HandoffError as exc:
            _show_error(self, exc)
            return
        if any(a.id == new_artifact.id for a in self._artifacts):
            _show_error(self, HandoffError(f"Context id {new_artifact.id!r} already used in this workflow."))
            return
        self._artifacts.append(new_artifact)
        self._refresh_artifacts_list()

    def _edit_artifact(self) -> None:
        item = self.artifacts_list.currentItem()
        if item is None:
            return
        artifact_id = item.data(256)
        existing = next(a for a in self._artifacts if a.id == artifact_id)
        dialog = _ArtifactDialog(artifact=existing, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            updated = dialog.result_artifact()
        except HandoffError as exc:
            _show_error(self, exc)
            return
        index = self._artifacts.index(existing)
        self._artifacts[index] = updated
        self._refresh_artifacts_list()

    def _remove_artifact(self) -> None:
        item = self.artifacts_list.currentItem()
        if item is None:
            return
        artifact_id = item.data(256)
        self._artifacts = [a for a in self._artifacts if a.id != artifact_id]
        self._refresh_artifacts_list()

    # -- Save -------------------------------------------------------------

    def _save(self) -> None:
        try:
            workflow = Workflow(
                id=self.id_edit.text().strip(),
                name=self.name_edit.text().strip(),
                description=self.description_edit.text().strip(),
                sources=list(self._sources),
                artifacts=list(self._artifacts),
                package_dir=self.package_dir_edit.text().strip() or None,
            )
            if self._is_new:
                self.workflow_manager.create(workflow)
            else:
                # last_sequence lives on disk, not in this in-memory copy
                # -- preserve whatever PACK has already advanced it to.
                current = self.workflow_manager.load(workflow.id)
                workflow.last_sequence = current.last_sequence
                self.workflow_manager.save(workflow)
        except HandoffError as exc:
            _show_error(self, exc)
            return
        self.status_label.setText(f"Saved {workflow.id!r}.")
        if self._on_saved:
            self._on_saved(workflow)
        self.close()
