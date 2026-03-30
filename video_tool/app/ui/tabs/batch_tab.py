from __future__ import annotations

from typing import Callable

from PySide6.QtWidgets import (
    QLabel,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)


class BatchTab(QWidget):
    def __init__(self, on_add_batch_urls: Callable[[list[str], int], None], on_start_queue: Callable[[], None]) -> None:
        super().__init__()
        self.on_add_batch_urls = on_add_batch_urls
        self.on_start_queue = on_start_queue

        self.urls_edit = QTextEdit()
        self.urls_edit.setPlaceholderText("One URL per line")

        self.limit_input = QSpinBox()
        self.limit_input.setRange(1, 5000)
        self.limit_input.setValue(20)

        add_btn = QPushButton("Add Batch Download Tasks")
        add_btn.clicked.connect(self._add_batch)

        run_btn = QPushButton("Start Queue")
        run_btn.clicked.connect(self.on_start_queue)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Batch URLs"))
        layout.addWidget(self.urls_edit)
        layout.addWidget(QLabel("Channel limit"))
        layout.addWidget(self.limit_input)
        layout.addWidget(add_btn)
        layout.addWidget(run_btn)

    def _add_batch(self) -> None:
        urls = [line.strip() for line in self.urls_edit.toPlainText().splitlines() if line.strip()]
        if not urls:
            return
        self.on_add_batch_urls(urls, self.limit_input.value())
