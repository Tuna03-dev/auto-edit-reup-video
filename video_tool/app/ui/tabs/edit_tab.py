from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class EditTab(QWidget):
    def __init__(
        self,
        on_load_templates: Callable[[], list[str]],
        on_save_template: Callable[[str, str, str, str, str], None],
        on_add_batch_apply: Callable[[str, str], None],
        on_export_ratio_changed: Callable[[str], None],
    ) -> None:
        super().__init__()
        self.on_load_templates = on_load_templates
        self.on_save_template = on_save_template
        self.on_add_batch_apply = on_add_batch_apply
        self.on_export_ratio_changed = on_export_ratio_changed

        root = QVBoxLayout(self)

        self.template_combo = QComboBox()

        self.export_ratio_combo = QComboBox()
        self.export_ratio_combo.addItem("Template default", "template")
        self.export_ratio_combo.addItem("9:16", "9:16")
        self.export_ratio_combo.addItem("16:9", "16:9")
        self.export_ratio_combo.addItem("1:1", "1:1")
        self.export_ratio_combo.addItem("4:5", "4:5")
        self.export_ratio_combo.addItem("19:6", "19:6")
        self.export_ratio_combo.currentIndexChanged.connect(self._emit_ratio_changed)

        refresh_btn = QPushButton("Refresh Templates")
        refresh_btn.clicked.connect(self._refresh_templates)

        self.new_template_name = QLineEdit()
        self.new_template_name.setPlaceholderText("Template name")

        self.layer_type_combo = QComboBox()
        self.layer_type_combo.addItems(["text", "image", "box"])

        self.position_combo = QComboBox()
        self.position_combo.addItems(["top-left", "top-right", "bottom-left", "bottom-right", "center"])

        self.text_value_input = QLineEdit()
        self.text_value_input.setPlaceholderText("Text for layer type = text")

        self.image_path_input = QLineEdit()
        self.image_path_input.setPlaceholderText("Image path for layer type = image")

        image_browse_btn = QPushButton("Browse")
        image_browse_btn.clicked.connect(self._browse_image)

        image_row = QHBoxLayout()
        image_row.addWidget(self.image_path_input)
        image_row.addWidget(image_browse_btn)

        save_template_btn = QPushButton("Save Custom Template")
        save_template_btn.clicked.connect(self._save_template)

        choose_layer_btn = QPushButton("Choose Active Layer...")
        choose_layer_btn.clicked.connect(self._choose_layer)

        template_form = QFormLayout()
        template_form.addRow(QLabel("Current template"), self.template_combo)
        template_form.addRow(QLabel("Export ratio"), self.export_ratio_combo)
        template_form.addRow(refresh_btn)
        template_form.addRow(choose_layer_btn)
        template_form.addRow(QLabel("New template name"), self.new_template_name)
        template_form.addRow(QLabel("Layer type"), self.layer_type_combo)
        template_form.addRow(QLabel("Position"), self.position_combo)
        template_form.addRow(QLabel("Text value"), self.text_value_input)
        template_form.addRow(QLabel("Image path"), image_row)
        template_form.addRow(save_template_btn)

        self.batch_folder_input = QLineEdit()
        self.batch_folder_input.setPlaceholderText("Folder containing videos for batch render")

        batch_browse_btn = QPushButton("Browse")
        batch_browse_btn.clicked.connect(self._browse_batch_folder)

        batch_row = QHBoxLayout()
        batch_row.addWidget(self.batch_folder_input)
        batch_row.addWidget(batch_browse_btn)

        apply_batch_btn = QPushButton("Add Apply Layer Tasks (Batch Folder)")
        apply_batch_btn.clicked.connect(self._apply_batch)

        apply_form = QFormLayout()
        apply_form.addRow(QLabel("Note"), QLabel("Apply to current preview is now in right Preview panel."))
        apply_form.addRow(QLabel("Batch source folder"), batch_row)
        apply_form.addRow(apply_batch_btn)

        root.addLayout(template_form)
        root.addSpacing(10)
        root.addLayout(apply_form)

        self._refresh_templates()
        self._emit_ratio_changed()

    def refresh_templates(self) -> None:
        self._refresh_templates()

    def _refresh_templates(self) -> None:
        current = self.template_combo.currentText().strip()
        names = self.on_load_templates()
        self.template_combo.clear()
        self.template_combo.addItems(names)
        index = self.template_combo.findText(current)
        if index >= 0:
            self.template_combo.setCurrentIndex(index)

    def _browse_image(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select image",
            "",
            "Images (*.png *.jpg *.jpeg *.webp)",
        )
        if file_path:
            self.image_path_input.setText(file_path)

    def _browse_batch_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Select batch folder")
        if selected:
            self.batch_folder_input.setText(selected)

    def _save_template(self) -> None:
        self.on_save_template(
            self.new_template_name.text().strip(),
            self.layer_type_combo.currentText(),
            self.position_combo.currentText(),
            self.text_value_input.text().strip(),
            self.image_path_input.text().strip(),
        )
        self._refresh_templates()

    def _choose_layer(self) -> None:
        names = self.on_load_templates()
        if not names:
            return
        selected, ok = QInputDialog.getItem(
            self,
            "Choose Layer Template",
            "Layer",
            names,
            0,
            False,
        )
        if not ok or not selected:
            return
        index = self.template_combo.findText(selected)
        if index >= 0:
            self.template_combo.setCurrentIndex(index)

    def _apply_batch(self) -> None:
        folder = self.batch_folder_input.text().strip()
        template_name = self.template_combo.currentText().strip()
        if not folder or not template_name:
            return
        self.on_add_batch_apply(folder, template_name)

    def _emit_ratio_changed(self) -> None:
        ratio = str(self.export_ratio_combo.currentData())
        self.on_export_ratio_changed(ratio)
