from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.models.media_item import MediaItem


class DownloadTab(QWidget):
    def __init__(
        self,
        on_load_url: Callable[[str, int], list[MediaItem]],
        on_preview_selected: Callable[[MediaItem], None],
        on_queue_selected: Callable[[list[MediaItem]], None],
    ) -> None:
        super().__init__()
        self.on_load_url = on_load_url
        self.on_preview_selected = on_preview_selected
        self.on_queue_selected = on_queue_selected
        self.items: list[MediaItem] = []

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste YouTube/Douyin video, playlist, or channel URL")

        self.limit_input = QSpinBox()
        self.limit_input.setRange(1, 5000)
        self.limit_input.setValue(20)

        self.results_list = QListWidget()
        self.results_list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.results_list.itemSelectionChanged.connect(self._preview_selected)

        load_btn = QPushButton("Load URL")
        load_btn.clicked.connect(self._load_url)

        preview_btn = QPushButton("Preview Selected")
        preview_btn.clicked.connect(self._preview_selected)

        queue_btn = QPushButton("Queue Selected With Layer")
        queue_btn.clicked.connect(self._queue_selected)

        queue_all_btn = QPushButton("Queue All With Layer")
        queue_all_btn.clicked.connect(self._queue_all)

        actions = QHBoxLayout()
        actions.addWidget(preview_btn)
        actions.addWidget(queue_btn)
        actions.addWidget(queue_all_btn)

        form = QFormLayout()
        form.addRow(QLabel("URL"), self.url_input)
        form.addRow(QLabel("Max videos to load"), self.limit_input)
        form.addRow(load_btn)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addWidget(QLabel("Detected videos"))
        root.addWidget(self.results_list)
        root.addLayout(actions)

    def _load_url(self) -> None:
        url = self.url_input.text().strip()
        if not url:
            return
        self.items = self.on_load_url(url, self.limit_input.value())
        self._render_items()

    def _render_items(self) -> None:
        self.results_list.clear()
        for item in self.items:
            text = f"{item.title} | {item.duration_label} | {item.uploader}"
            row = QListWidgetItem(text)
            row.setData(Qt.ItemDataRole.UserRole, item)
            self.results_list.addItem(row)

    def _preview_selected(self) -> None:
        selected_rows = self.results_list.selectedItems()
        if not selected_rows:
            return
        item = selected_rows[0].data(Qt.ItemDataRole.UserRole)
        if item:
            self.on_preview_selected(item)

    def _queue_selected(self) -> None:
        selected_rows = self.results_list.selectedItems()
        if not selected_rows:
            return
        selected_items: list[MediaItem] = []
        for row in selected_rows:
            item = row.data(Qt.ItemDataRole.UserRole)
            if item:
                selected_items.append(item)
        if selected_items:
            self.on_queue_selected(selected_items)

    def _queue_all(self) -> None:
        if self.items:
            self.on_queue_selected(self.items)
