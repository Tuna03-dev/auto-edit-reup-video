from __future__ import annotations

from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget, QTableWidgetItem

from app.models.task import Task


class QueueTable(QTableWidget):
    def __init__(self) -> None:
        super().__init__(0, 5)
        self.setHorizontalHeaderLabels(["Task ID", "Type", "Status", "Progress", "Message"])
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self._row_by_id: dict[str, int] = {}

    def upsert_task(self, task: Task) -> None:
        row = self._row_by_id.get(task.id)
        if row is None:
            row = self.rowCount()
            self.insertRow(row)
            self._row_by_id[task.id] = row

        values = [
            task.id,
            task.task_type.value,
            task.status.value,
            f"{task.progress}%",
            task.message,
        ]

        for col, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setToolTip(value)
            self.setItem(row, col, item)

    def set_tasks(self, tasks: list[Task]) -> None:
        self.setRowCount(0)
        self._row_by_id.clear()
        for task in tasks:
            self.upsert_task(task)

    def selected_task_id(self) -> str | None:
        selected_rows = self.selectionModel().selectedRows()
        if not selected_rows:
            return None
        row = selected_rows[0].row()
        id_item = self.item(row, 0)
        if not id_item:
            return None
        return id_item.text().strip() or None

    def message_by_row(self, row: int) -> str:
        message_item = self.item(row, 4)
        if not message_item:
            return ""
        return message_item.text()
