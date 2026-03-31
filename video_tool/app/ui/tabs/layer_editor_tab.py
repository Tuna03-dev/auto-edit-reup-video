from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from app.core.layer_model import CanvasState
from app.ui.widgets.canvas_editor import CanvasEditor


class LayerEditorTab(QWidget):
    def __init__(
        self,
        on_save_preset: Callable[[CanvasState], str],
        on_queue_batch_render: Callable[[str, CanvasState], None],
    ) -> None:
        super().__init__()
        self.on_save_preset = on_save_preset
        self.on_queue_batch_render = on_queue_batch_render

        root = QVBoxLayout(self)

        self.editor = CanvasEditor()

        self.batch_folder_input = QLineEdit()
        self.batch_folder_input.setPlaceholderText("Folder containing videos for batch render")

        save_btn = QPushButton("Save Preset")
        save_btn.clicked.connect(self._save_preset)

        queue_batch_btn = QPushButton("Queue Batch Render With Current Preset")
        queue_batch_btn.clicked.connect(self._queue_batch)

        actions = QHBoxLayout()
        actions.addWidget(save_btn)
        actions.addWidget(queue_batch_btn)

        batch_form = QFormLayout()
        batch_form.addRow(QLabel("Batch source folder"), self.batch_folder_input)

        root.addWidget(self.editor)
        root.addLayout(actions)
        root.addLayout(batch_form)

    def current_state(self) -> CanvasState:
        return self.editor.current_state()

    def state_with_ratio_override(self, ratio: str | None) -> CanvasState:
        return self.editor.state_with_ratio_override(ratio)

    def _save_preset(self) -> None:
        self.on_save_preset(self.current_state())

    def _queue_batch(self) -> None:
        folder = self.batch_folder_input.text().strip()
        if not folder:
            return
        self.on_queue_batch_render(folder, self.current_state())
