from __future__ import annotations

from PySide6.QtWidgets import QProgressBar


class AppProgressBar(QProgressBar):
    def __init__(self) -> None:
        super().__init__()
        self.setRange(0, 100)
        self.setValue(0)
