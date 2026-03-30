from __future__ import annotations

from PySide6.QtCore import QObject, Signal


class AppEvents(QObject):
    task_added = Signal(str)
    task_removed = Signal(str)
    task_started = Signal(str)
    task_progress = Signal(str, int, str)
    task_finished = Signal(str, bool, str)


events = AppEvents()
