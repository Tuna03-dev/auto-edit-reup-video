from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from app.core.downloader import Downloader
from app.core.editor import Editor
from app.core.queue_manager import QueueManager
from app.models.task import TaskType

logger = logging.getLogger(__name__)


class BatchProcessor:
    def __init__(
        self,
        queue_manager: QueueManager,
        download_dir: Path,
        output_dir: Path,
        quality: str,
        resolution: int,
        channel_limit: int,
        template_lookup: Callable[[str], dict | None],
        cookies_file: str | None = None,
    ) -> None:
        self.queue_manager = queue_manager
        self.downloader = Downloader(download_dir, cookies_file=cookies_file)
        self.editor = Editor(output_dir)
        self.quality = quality
        self.resolution = resolution
        self.channel_limit = channel_limit
        self.template_lookup = template_lookup

    def process_next(self) -> bool:
        task = self.queue_manager.get_next()
        if not task:
            return False

        try:
            if task.task_type == TaskType.DOWNLOAD_VIDEO:
                url = str(task.payload["url"])
                download_dir = task.payload.get("download_dir")
                self.downloader.download_url(
                    url=url,
                    quality=self.quality,
                    resolution=self.resolution,
                    output_dir=Path(str(download_dir)) if download_dir else None,
                    progress_callback=lambda p, m: self.queue_manager.update_progress(
                        task.id, p, m
                    ),
                )
                self.queue_manager.finish(task.id, True, "Video download completed")

            elif task.task_type == TaskType.DOWNLOAD_CHANNEL:
                url = str(task.payload["url"])
                limit = int(task.payload.get("limit") or self.channel_limit)
                download_dir = task.payload.get("download_dir")
                self.downloader.download_url(
                    url=url,
                    quality=self.quality,
                    resolution=self.resolution,
                    limit=limit,
                    output_dir=Path(str(download_dir)) if download_dir else None,
                    progress_callback=lambda p, m: self.queue_manager.update_progress(
                        task.id, p, m
                    ),
                )
                self.queue_manager.finish(task.id, True, f"Channel download completed (limit={limit})")

            elif task.task_type == TaskType.EDIT_TRIM:
                input_path = Path(str(task.payload["input"]))
                start_sec = int(task.payload["start"])
                end_sec = int(task.payload["end"])
                output_name = str(task.payload["output"])
                self.editor.trim(input_path, start_sec, end_sec, output_name)
                self.queue_manager.finish(task.id, True, "Trim completed")

            elif task.task_type == TaskType.EDIT_MERGE:
                inputs = [Path(str(p)) for p in task.payload["inputs"]]
                output_name = str(task.payload["output"])
                self.editor.merge(inputs, output_name)
                self.queue_manager.finish(task.id, True, "Merge completed")

            elif task.task_type == TaskType.EDIT_APPLY_TEMPLATE:
                input_path = Path(str(task.payload["input"]))
                output_name = str(task.payload["output"])
                template_name = str(task.payload["template_name"])
                template = self.template_lookup(template_name)
                if not template:
                    raise ValueError(f"Template not found: {template_name}")
                canvas_ratio = str(task.payload.get("canvas_ratio", "")).strip()
                if canvas_ratio:
                    template = dict(template)
                    template["canvas_ratio"] = canvas_ratio
                self.editor.apply_template(input_path, template, output_name)
                self.queue_manager.finish(task.id, True, f"Applied template: {template_name}")

            elif task.task_type == TaskType.EDIT_APPLY_TEMPLATE_FROM_URL:
                source_url = str(task.payload["source_url"])
                output_name = str(task.payload["output"])
                template_name = str(task.payload["template_name"])
                template = self.template_lookup(template_name)
                if not template:
                    raise ValueError(f"Template not found: {template_name}")
                canvas_ratio = str(task.payload.get("canvas_ratio", "")).strip()
                if canvas_ratio:
                    template = dict(template)
                    template["canvas_ratio"] = canvas_ratio

                stream_url, _title = self.downloader.resolve_playback_url(
                    source_url,
                    resolution=self.resolution,
                )
                self.editor.apply_template(stream_url, template, output_name)
                self.queue_manager.finish(
                    task.id,
                    True,
                    f"Applied template from preview source: {template_name}",
                )

            else:
                self.queue_manager.finish(task.id, False, "Unsupported task type")

        except Exception as exc:  # noqa: BLE001
            logger.exception("Task failed: %s", task.id)
            self.queue_manager.finish(task.id, False, str(exc))

        return True

    def process_all(self) -> None:
        while self.process_next():
            pass
