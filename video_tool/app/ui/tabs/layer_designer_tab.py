from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class LayerDesignerTab(QWidget):
    def __init__(
        self,
        on_save_layout_template: Callable[[str, str, str, str], None],
    ) -> None:
        super().__init__()
        self.on_save_layout_template = on_save_layout_template

        self.template_name_input = QLineEdit("layout_19x6")
        self.canvas_ratio_input = QLineEdit("19:6")
        self.top_text_input = QLineEdit("xin chao")
        self.bottom_text_input = QLineEdit("cam on")

        self.top_text_input.textChanged.connect(self._update_preview)
        self.bottom_text_input.textChanged.connect(self._update_preview)
        self.canvas_ratio_input.textChanged.connect(self._update_preview)

        save_btn = QPushButton("Save Layout Template")
        save_btn.clicked.connect(self._save)

        preset_btn = QPushButton("Use Example Values")
        preset_btn.clicked.connect(self._load_example)

        form = QFormLayout()
        form.addRow("Template name", self.template_name_input)
        form.addRow("Canvas ratio", self.canvas_ratio_input)
        form.addRow("Top text", self.top_text_input)
        form.addRow("Bottom text", self.bottom_text_input)

        self.preview_frame = QFrame()
        self.preview_frame.setStyleSheet(
            "QFrame {"
            "background-color: #151821;"
            "border: 1px solid #2f3542;"
            "border-radius: 10px;"
            "}"
        )
        canvas = QGridLayout(self.preview_frame)
        canvas.setContentsMargins(18, 18, 18, 18)
        canvas.setVerticalSpacing(12)

        self.preview_top_label = QLabel()
        self.preview_top_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_top_label.setStyleSheet("color: #f3f6ff; font-size: 16px; font-weight: 600;")

        self.preview_video_box = QLabel()
        self.preview_video_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_video_box.setMinimumHeight(120)
        self.preview_video_box.setStyleSheet(
            "background-color: #0c0f16;"
            "color: #93a0be;"
            "border: 1px dashed #4a546e;"
            "border-radius: 8px;"
            "font-size: 13px;"
        )

        self.preview_bottom_label = QLabel()
        self.preview_bottom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_bottom_label.setStyleSheet("color: #f3f6ff; font-size: 15px;")

        canvas.addWidget(self.preview_top_label, 0, 0)
        canvas.addWidget(self.preview_video_box, 1, 0)
        canvas.addWidget(self.preview_bottom_label, 2, 0)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addWidget(self.preview_frame)
        root.addWidget(save_btn)
        root.addWidget(preset_btn)
        self._update_preview()

    def _load_example(self) -> None:
        self.template_name_input.setText("layout_19x6_example")
        self.canvas_ratio_input.setText("19:6")
        self.top_text_input.setText("xin chao")
        self.bottom_text_input.setText("cam on")
        self._update_preview()

    def _save(self) -> None:
        self.on_save_layout_template(
            self.template_name_input.text().strip(),
            self.canvas_ratio_input.text().strip(),
            self.top_text_input.text().strip(),
            self.bottom_text_input.text().strip(),
        )

    def _update_preview(self) -> None:
        ratio_text = self.canvas_ratio_input.text().strip() or "19:6"
        top_text = self.top_text_input.text().strip() or "(top text)"
        bottom_text = self.bottom_text_input.text().strip() or "(bottom text)"

        self.preview_top_label.setText(top_text)
        self.preview_bottom_label.setText(bottom_text)
        self.preview_video_box.setText(
            "Video Layer (Original)\n"
            "Center Aligned\n"
            f"Canvas Ratio: {ratio_text}"
        )
