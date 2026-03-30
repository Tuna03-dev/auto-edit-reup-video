from __future__ import annotations

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from app.core.batch_processor import BatchProcessor


class WorkerSignals(QObject):
    finished = Signal()


class TaskWorker(QRunnable):
    def __init__(self, batch_processor: BatchProcessor) -> None:
        super().__init__()
        self.batch_processor = batch_processor
        self.signals = WorkerSignals()

    @Slot()
    def run(self) -> None:
        self.batch_processor.process_all()
        self.signals.finished.emit()
