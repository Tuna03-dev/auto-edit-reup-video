from __future__ import annotations

from collections import deque
from threading import RLock

from app.models.task import Task, TaskStatus
from app.utils.events import events


class QueueManager:
    def __init__(self) -> None:
        self._queue: deque[str] = deque()
        self._tasks: dict[str, Task] = {}
        self._lock = RLock()

    @property
    def tasks(self) -> list[Task]:
        with self._lock:
            return list(self._tasks.values())

    def pending_count(self) -> int:
        with self._lock:
            return len(self._queue)

    def add_task(self, task: Task) -> None:
        with self._lock:
            self._tasks[task.id] = task
            self._queue.append(task.id)
        events.task_added.emit(task.id)

    def remove_task(self, task_id: str) -> bool:
        with self._lock:
            task = self._tasks.get(task_id)
            if not task:
                return False

            if task.status == TaskStatus.RUNNING:
                return False

            if task_id in self._queue:
                self._queue.remove(task_id)

            del self._tasks[task_id]
        events.task_removed.emit(task_id)
        return True

    def remove_completed_tasks(self) -> int:
        with self._lock:
            removable_ids = [
                task_id
                for task_id, task in self._tasks.items()
                if task.status in (TaskStatus.SUCCESS, TaskStatus.FAILED, TaskStatus.CANCELLED)
            ]

            for task_id in removable_ids:
                if task_id in self._queue:
                    self._queue.remove(task_id)
                del self._tasks[task_id]
            events.task_removed.emit(task_id)

        return len(removable_ids)

    def get_next(self) -> Task | None:
        with self._lock:
            if not self._queue:
                return None
            task_id = self._queue.popleft()
            task = self._tasks[task_id]
            task.status = TaskStatus.RUNNING
            task.message = "Running"
        events.task_started.emit(task.id)
        return task

    def update_progress(self, task_id: str, progress: int, message: str) -> None:
        with self._lock:
            if task_id not in self._tasks:
                return
            task = self._tasks[task_id]
            task.progress = progress
            task.message = message
        events.task_progress.emit(task_id, progress, message)

    def finish(self, task_id: str, success: bool, message: str) -> None:
        with self._lock:
            if task_id not in self._tasks:
                return
            task = self._tasks[task_id]
            task.status = TaskStatus.SUCCESS if success else TaskStatus.FAILED
            task.progress = 100 if success else task.progress
            task.message = message
        events.task_finished.emit(task_id, success, message)
