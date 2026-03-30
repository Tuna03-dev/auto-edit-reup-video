from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.batch_processor import BatchProcessor
from app.core.downloader import Downloader
from app.core.queue_manager import QueueManager
from app.models.media_item import MediaItem
from app.models.task import Task, TaskType
from app.services.layer_template_service import LayerTemplateService
from app.services.platform_detector import Platform, detect_platform
from app.ui.tabs.batch_tab import BatchTab
from app.ui.tabs.download_tab import DownloadTab
from app.ui.tabs.edit_tab import EditTab
from app.ui.tabs.layer_designer_tab import LayerDesignerTab
from app.ui.tabs.settings_tab import SettingsTab
from app.ui.widgets.progress_bar import AppProgressBar
from app.ui.widgets.queue_table import QueueTable
from app.ui.widgets.video_preview import VideoPreview
from app.utils.events import events
from app.utils.file_utils import sanitize_filename
from app.workers.task_worker import TaskWorker


class MainWindow(QMainWindow):
    def __init__(self, base_dir: Path) -> None:
        super().__init__()
        self.base_dir = base_dir
        self.settings_path = self.base_dir / "config" / "settings.json"
        self.settings = self._load_settings()

        self.queue_manager = QueueManager()
        self.layer_templates = LayerTemplateService(self.base_dir / "config" / "layer_templates.json")
        self.probe_downloader = Downloader(
            self.base_dir / self.settings["download_dir"],
            cookies_file=self.settings.get("cookies_file") or None,
        )
        self.current_preview_item: MediaItem | None = None
        self.applied_template_by_url: dict[str, str] = {}
        self.applied_ratio_by_url: dict[str, str] = {}
        self.thread_pool = QThreadPool.globalInstance()

        self.setWindowTitle("Video Tool - YouTube/Douyin Downloader + Basic Editor")
        self.resize(1200, 760)

        root = QWidget()
        root_layout = QVBoxLayout(root)

        splitter = QSplitter()
        root_layout.addWidget(splitter)

        self.tabs = QTabWidget()
        self.download_tab = DownloadTab(
            on_load_url=self.load_url_items,
            on_preview_selected=self.preview_media_item,
            on_queue_selected=self.queue_selected_items,
        )
        self.edit_tab = EditTab(
            on_load_templates=self.load_template_names,
            on_save_template=self.save_template,
            on_add_batch_apply=self.add_batch_apply_tasks,
        )
        self.layer_designer_tab = LayerDesignerTab(self.save_layout_template)
        self.batch_tab = BatchTab(self.add_batch_urls, self.start_queue)
        self.settings_tab = SettingsTab(
            default_download_dir=self.settings["download_dir"],
            default_output_dir=self.settings["output_dir"],
            default_workers=self.settings["max_workers"],
            default_resolution=int(self.settings["resolution"]),
            default_cookies_file=self.settings.get("cookies_file", ""),
            on_save=self.save_settings,
        )

        self.tabs.addTab(self.download_tab, "Download")
        self.tabs.addTab(self.edit_tab, "Edit")
        self.tabs.addTab(self.layer_designer_tab, "Layer Designer")
        self.tabs.addTab(self.batch_tab, "Batch")
        self.tabs.addTab(self.settings_tab, "Settings")

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        self.preview = VideoPreview()
        self.progress_bar = AppProgressBar()
        self.queue_table = QueueTable()
        self.preview_template_combo = QComboBox()
        self.preview_ratio_combo = QComboBox()
        self.preview_ratio_combo.addItem("Template default", "template")
        self.preview_ratio_combo.addItem("9:16", "9:16")
        self.preview_ratio_combo.addItem("16:9", "16:9")
        self.preview_ratio_combo.addItem("1:1", "1:1")
        self.preview_ratio_combo.addItem("4:5", "4:5")
        self.preview_ratio_combo.addItem("19:6", "19:6")
        self.preview_ratio_combo.currentIndexChanged.connect(self._update_preview_ratio)
        self.apply_preview_layer_btn = QPushButton("Apply Layer To Preview")
        self.render_preview_btn = QPushButton("Render Edited Video")
        self.apply_preview_layer_btn.clicked.connect(self.apply_layer_to_preview)
        self.render_preview_btn.clicked.connect(self.render_preview_video)
        self.delete_task_btn = QPushButton("Delete Selected Task")
        self.clear_completed_btn = QPushButton("Clear Completed")
        self.delete_task_btn.clicked.connect(self.delete_selected_task)
        self.clear_completed_btn.clicked.connect(self.clear_completed_tasks)
        self.queue_table.itemSelectionChanged.connect(self._update_queue_actions)
        self.queue_table.cellDoubleClicked.connect(self.show_task_message_dialog)
        self.delete_task_btn.setEnabled(False)

        actions_row = QHBoxLayout()
        actions_row.addWidget(self.delete_task_btn)
        actions_row.addWidget(self.clear_completed_btn)

        preview_apply_row = QHBoxLayout()
        preview_apply_row.addWidget(QLabel("Layer"))
        preview_apply_row.addWidget(self.preview_template_combo, 1)
        preview_apply_row.addWidget(QLabel("Ratio"))
        preview_apply_row.addWidget(self.preview_ratio_combo)
        preview_apply_row.addWidget(self.apply_preview_layer_btn)
        preview_apply_row.addWidget(self.render_preview_btn)

        right_layout.addWidget(self.preview)
        right_layout.addLayout(preview_apply_row)
        right_layout.addWidget(self.progress_bar)
        right_layout.addWidget(self.queue_table)
        right_layout.addLayout(actions_row)

        splitter.addWidget(self.tabs)
        splitter.addWidget(right_panel)
        splitter.setSizes([500, 700])

        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar())

        events.task_added.connect(self._refresh_table)
        events.task_removed.connect(self._refresh_table)
        events.task_started.connect(self._refresh_table)
        events.task_progress.connect(self._on_task_progress)
        events.task_finished.connect(self._on_task_finished)

        self.refresh_template_controls()

    def _load_settings(self) -> dict:
        loaded = json.loads(self.settings_path.read_text(encoding="utf-8"))
        loaded.setdefault("resolution", 1080)
        loaded.setdefault("download_dir", "downloads")
        loaded.setdefault("output_dir", "exports")
        loaded.setdefault("quality", "bestvideo+bestaudio/best")
        loaded.setdefault("limit_per_channel", 20)
        loaded.setdefault("max_workers", 3)
        loaded.setdefault("cookies_file", "")
        return loaded

    def save_settings(
        self,
        download_dir: str,
        output_dir: str,
        max_workers: int,
        resolution: int,
        cookies_file: str,
    ) -> None:
        self.settings["download_dir"] = download_dir or "downloads"
        self.settings["output_dir"] = output_dir or "exports"
        self.settings["max_workers"] = max_workers
        self.settings["resolution"] = resolution
        self.settings["cookies_file"] = cookies_file or ""
        self.probe_downloader = Downloader(
            self.base_dir / self.settings["download_dir"],
            cookies_file=cookies_file or None,
        )
        self.settings_path.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")
        self.statusBar().showMessage("Settings saved", 3000)

    def add_download_video_task(self, url: str) -> None:
        payload = {"url": url}
        task = Task(task_type=TaskType.DOWNLOAD_VIDEO, payload=payload)
        self.queue_manager.add_task(task)

    def add_download_channel_task(self, url: str, limit: int) -> None:
        payload: dict[str, str | int] = {"url": url, "limit": limit}
        task = Task(
            task_type=TaskType.DOWNLOAD_CHANNEL,
            payload=payload,
        )
        self.queue_manager.add_task(task)

    def load_url_items(self, url: str, limit: int) -> list[MediaItem]:
        try:
            items = self.probe_downloader.probe_url(url, limit=limit)
        except Exception as exc:  # noqa: BLE001
            self.statusBar().showMessage(f"Load URL failed: {exc}", 4000)
            return []

        self.statusBar().showMessage(f"Loaded {len(items)} videos", 3000)
        return items

    def preview_media_item(self, item: MediaItem) -> None:
        self.current_preview_item = item
        self.preview.show_item(item)
        self.statusBar().showMessage("Resolving stream for preview...", 2000)
        try:
            stream_url, _title = self.probe_downloader.resolve_playback_url(
                item.source_url,
                resolution=int(self.settings["resolution"]),
            )
        except Exception as exc:  # noqa: BLE001
            self.statusBar().showMessage(f"Preview stream error: {exc}", 5000)
            return

        self.preview.load_stream(stream_url, auto_play=True)
        self.statusBar().showMessage("Preview ready", 2000)

    def queue_selected_items(self, items: list[MediaItem]) -> None:
        queued = 0
        for item in items:
            if not item.source_url:
                continue
            template_name = self.applied_template_by_url.get(item.source_url)
            if template_name:
                canvas_ratio = self.applied_ratio_by_url.get(item.source_url)
                output_name = f"{sanitize_filename(item.title)}_{template_name}.mp4"
                payload = {
                    "source_url": item.source_url,
                    "template_name": template_name,
                    "output": output_name,
                }
                if canvas_ratio:
                    payload["canvas_ratio"] = canvas_ratio
                self.queue_manager.add_task(
                    Task(task_type=TaskType.EDIT_APPLY_TEMPLATE_FROM_URL, payload=payload)
                )
            else:
                self.add_download_video_task(item.source_url)
            queued += 1
        self.statusBar().showMessage(f"Queued {queued} videos", 3000)

    def add_trim_task(self, input_path: str, start: int, end: int, output: str) -> None:
        task = Task(
            task_type=TaskType.EDIT_TRIM,
            payload={"input": input_path, "start": start, "end": end, "output": output},
        )
        self.queue_manager.add_task(task)

    def add_merge_task(self, raw_inputs: str, output: str) -> None:
        inputs = [item.strip() for item in raw_inputs.split(";") if item.strip()]
        task = Task(
            task_type=TaskType.EDIT_MERGE,
            payload={"inputs": inputs, "output": output},
        )
        self.queue_manager.add_task(task)

    def load_template_names(self) -> list[str]:
        return self.layer_templates.list_template_names()

    def save_template(
        self,
        name: str,
        layer_type: str,
        position: str,
        text_value: str,
        image_path: str,
    ) -> None:
        try:
            self.layer_templates.save_simple_template(
                name=name,
                layer_type=layer_type,
                position=position,
                text_value=text_value,
                image_path=image_path,
            )
        except Exception as exc:  # noqa: BLE001
            self.statusBar().showMessage(f"Save template failed: {exc}", 5000)
            return
        self.edit_tab.refresh_templates()
        self.refresh_template_controls()
        self.statusBar().showMessage("Template saved", 3000)

    def add_apply_template_task(self, input_path: str, template_name: str, output_name: str) -> None:
        payload = {
            "input": input_path,
            "template_name": template_name,
            "output": output_name,
        }
        self.queue_manager.add_task(Task(task_type=TaskType.EDIT_APPLY_TEMPLATE, payload=payload))
        self.statusBar().showMessage("Apply-layer task added", 3000)

    def apply_layer_to_preview(self) -> None:
        if not self.current_preview_item:
            self.statusBar().showMessage("Select a video in preview first", 3000)
            return

        template_name = self.preview_template_combo.currentText().strip()
        if not template_name:
            self.statusBar().showMessage("Please choose a layer template", 3000)
            return

        template = self.layer_templates.get_template(template_name)
        if not template:
            self.statusBar().showMessage("Template not found", 3000)
            return

        ratio_to_apply = self._selected_preview_ratio() or str(template.get("canvas_ratio", "")).strip() or None
        self.preview.apply_template_overlay(template_name, template, canvas_ratio=ratio_to_apply)
        if self.current_preview_item and self.current_preview_item.source_url:
            source_url = self.current_preview_item.source_url
            self.applied_template_by_url[source_url] = template_name
            if ratio_to_apply:
                self.applied_ratio_by_url[source_url] = ratio_to_apply
            elif source_url in self.applied_ratio_by_url:
                del self.applied_ratio_by_url[source_url]
        self.statusBar().showMessage("Layer applied to preview. Click 'Render Edited Video' to export.", 4000)

    def render_preview_video(self) -> None:
        if not self.current_preview_item:
            self.statusBar().showMessage("Select a video in preview first", 3000)
            return

        source_url = self.current_preview_item.source_url
        template_name = self.applied_template_by_url.get(source_url)
        if not template_name:
            self.statusBar().showMessage("Apply a layer first before rendering", 3000)
            return

        canvas_ratio = self.applied_ratio_by_url.get(source_url)

        output_name = f"{sanitize_filename(self.current_preview_item.title)}_{template_name}.mp4"
        payload = {
            "source_url": source_url,
            "template_name": template_name,
            "output": output_name,
        }
        if canvas_ratio:
            payload["canvas_ratio"] = canvas_ratio
        self.queue_manager.add_task(Task(task_type=TaskType.EDIT_APPLY_TEMPLATE_FROM_URL, payload=payload))
        self.start_queue()
        output_dir = self.base_dir / self.settings["output_dir"]
        self.statusBar().showMessage(f"Rendering started. Output folder: {output_dir}", 6000)

    def _update_preview_ratio(self) -> None:
        """Update preview overlay layout when ratio combo is changed."""
        # Only update if there's an active template applied
        if self.current_preview_item and self.current_preview_item.source_url:
            source_url = self.current_preview_item.source_url
            if source_url in self.applied_template_by_url:
                # Re-apply the template with the new ratio
                self.apply_layer_to_preview()

    def add_batch_apply_tasks(self, folder: str, template_name: str) -> None:
        source = Path(folder)
        if not source.exists() or not source.is_dir():
            self.statusBar().showMessage("Batch folder not found", 4000)
            return

        video_exts = {".mp4", ".mov", ".mkv", ".webm"}
        files = [p for p in source.iterdir() if p.is_file() and p.suffix.lower() in video_exts]

        if not files:
            self.statusBar().showMessage("No video files found in folder", 4000)
            return

        queued = 0
        for file_path in files:
            out_name = f"{file_path.stem}_{template_name}.mp4"
            payload = {
                "input": str(file_path),
                "template_name": template_name,
                "output": out_name,
            }
            ratio = self._selected_preview_ratio()
            if ratio:
                payload["canvas_ratio"] = ratio
            self.queue_manager.add_task(Task(task_type=TaskType.EDIT_APPLY_TEMPLATE, payload=payload))
            queued += 1

        self.statusBar().showMessage(f"Added {queued} batch layer tasks", 4000)

    def save_layout_template(
        self,
        name: str,
        canvas_ratio: str,
        top_text: str,
        bottom_text: str,
    ) -> None:
        try:
            self.layer_templates.save_center_video_text_template(
                name=name,
                canvas_ratio=canvas_ratio,
                top_text=top_text,
                bottom_text=bottom_text,
            )
        except Exception as exc:  # noqa: BLE001
            self.statusBar().showMessage(f"Save layout failed: {exc}", 5000)
            return

        self.edit_tab.refresh_templates()
        self.refresh_template_controls()
        self.statusBar().showMessage("Layout template saved", 3000)

    def refresh_template_controls(self) -> None:
        names = self.layer_templates.list_template_names()
        current = self.preview_template_combo.currentText().strip()
        self.preview_template_combo.clear()
        self.preview_template_combo.addItems(names)
        index = self.preview_template_combo.findText(current)
        if index >= 0:
            self.preview_template_combo.setCurrentIndex(index)

    def _selected_preview_ratio(self) -> str | None:
        value = str(self.preview_ratio_combo.currentData() or "").strip()
        return None if value.lower() in ("", "template") else value

    def add_batch_urls(self, urls: list[str], limit: int) -> None:
        for url in urls:
            platform = detect_platform(url)
            if platform in (Platform.YOUTUBE, Platform.DOUYIN):
                is_channel = "/channel/" in url or "/@" in url
                task_type = TaskType.DOWNLOAD_CHANNEL if is_channel else TaskType.DOWNLOAD_VIDEO
                payload = {"url": url, "limit": limit}
                self.queue_manager.add_task(Task(task_type=task_type, payload=payload))
            else:
                self.statusBar().showMessage(f"Unsupported URL: {url}", 4000)

    def start_queue(self) -> None:
        processor = BatchProcessor(
            queue_manager=self.queue_manager,
            download_dir=self.base_dir / self.settings["download_dir"],
            output_dir=self.base_dir / self.settings["output_dir"],
            quality=self.settings["quality"],
            resolution=int(self.settings["resolution"]),
            channel_limit=int(self.settings["limit_per_channel"]),
            template_lookup=self.layer_templates.get_template,
            cookies_file=self.settings.get("cookies_file") or None,
        )
        worker = TaskWorker(processor)
        worker.signals.finished.connect(lambda: self.statusBar().showMessage("Queue completed", 5000))
        self.thread_pool.start(worker)

    def _refresh_table(self, _task_id: str) -> None:
        self.queue_table.set_tasks(self.queue_manager.tasks)
        self._update_queue_actions()

    def _update_queue_actions(self) -> None:
        self.delete_task_btn.setEnabled(self.queue_table.selected_task_id() is not None)
        has_completed = any(
            task.status.value in ("success", "failed", "cancelled")
            for task in self.queue_manager.tasks
        )
        self.clear_completed_btn.setEnabled(has_completed)

    def delete_selected_task(self) -> None:
        task_id = self.queue_table.selected_task_id()
        if not task_id:
            self.statusBar().showMessage("Please select a task to delete", 3000)
            return

        removed = self.queue_manager.remove_task(task_id)
        if removed:
            self.statusBar().showMessage("Task deleted", 3000)
            return

        self.statusBar().showMessage("Cannot delete a running task", 3000)

    def clear_completed_tasks(self) -> None:
        removed_count = self.queue_manager.remove_completed_tasks()
        if removed_count == 0:
            self.statusBar().showMessage("No completed tasks to clear", 3000)
            return

        self.statusBar().showMessage(f"Cleared {removed_count} completed tasks", 3000)

    def _on_task_progress(self, task_id: str, progress: int, message: str) -> None:
        self.progress_bar.setValue(progress)
        self.statusBar().showMessage(f"{task_id[:8]}: {message}")
        self._refresh_table(task_id)

    def _on_task_finished(self, task_id: str, success: bool, message: str) -> None:
        self.statusBar().showMessage(f"{task_id[:8]}: {message}", 5000)
        self._refresh_table(task_id)

    def show_task_message_dialog(self, row: int, _column: int) -> None:
        full_message = self.queue_table.message_by_row(row)
        if not full_message:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle("Task Message")
        dialog.resize(760, 280)

        layout = QVBoxLayout(dialog)
        editor = QTextEdit()
        editor.setReadOnly(True)
        editor.setPlainText(full_message)
        layout.addWidget(editor)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(dialog.reject)
        buttons.accepted.connect(dialog.accept)
        buttons.clicked.connect(dialog.close)
        layout.addWidget(buttons)

        dialog.exec()
