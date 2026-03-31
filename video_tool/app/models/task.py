from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any
from uuid import uuid4


class TaskType(str, Enum):
    DOWNLOAD_VIDEO = "download_video"
    DOWNLOAD_CHANNEL = "download_channel"
    EDIT_TRIM = "edit_trim"
    EDIT_MERGE = "edit_merge"
    EDIT_APPLY_TEMPLATE = "edit_apply_template"
    EDIT_APPLY_TEMPLATE_FROM_URL = "edit_apply_template_from_url"
    EDIT_RENDER_CANVAS = "edit_render_canvas"
    EDIT_RENDER_CANVAS_FROM_URL = "edit_render_canvas_from_url"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(slots=True)
class Task:
    task_type: TaskType
    payload: dict[str, Any]
    id: str = field(default_factory=lambda: str(uuid4()))
    status: TaskStatus = TaskStatus.PENDING
    progress: int = 0
    message: str = "Waiting"
    created_at: datetime = field(default_factory=datetime.utcnow)
