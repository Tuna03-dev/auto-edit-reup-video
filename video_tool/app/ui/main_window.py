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
from app.core.layer_model import CanvasState
from app.core.preset_manager import PresetManager
from app.models.media_item import MediaItem
from app.models.task import Task, TaskType
from app.services.platform_detector import Platform, detect_platform
from app.ui.tabs.batch_tab import BatchTab
from app.ui.tabs.download_tab import DownloadTab
from app.ui.tabs.layer_editor_tab import LayerEditorTab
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
        self.preset_manager = PresetManager(self.base_dir / "presets")
        self.probe_downloader = Downloader(
            self.base_dir / self.settings["download_dir"],
            cookies_file=self.settings.get("cookies_file") or None,
        )
        self.current_preview_item: MediaItem | None = None
        self.applied_ratio_by_url: dict[str, str] = {}
        self.applied_canvas_state_by_url: dict[str, str] = {}
        self._preview_local_cache_by_url: dict[str, Path] = {}
        self._preview_fallback_in_progress = False
        self._queue_workers_running = 0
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
        self.layer_editor_tab = LayerEditorTab(
            on_save_preset=self.save_canvas_preset,
            on_queue_batch_render=self.add_batch_canvas_tasks,
        )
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
        self.tabs.addTab(self.layer_editor_tab, "Layer Editor")
        self.tabs.addTab(self.batch_tab, "Batch")
        self.tabs.addTab(self.settings_tab, "Settings")

        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        self.preview = VideoPreview()
        self.progress_bar = AppProgressBar()
        self.queue_table = QueueTable()
        self.preview_ratio_combo = QComboBox()
        self.preview_ratio_combo.addItem("9:16", "9:16")
        self.preview_ratio_combo.addItem("16:9", "16:9")
        self.preview_ratio_combo.addItem("1:1", "1:1")
        self.preview_ratio_combo.addItem("4:5", "4:5")
        self.preview_ratio_combo.currentIndexChanged.connect(self._update_preview_ratio)
        self.preview.playback_error.connect(self._on_preview_playback_error)
        self.apply_preview_layer_btn = QPushButton("Apply Layer To Preview")
        self.apply_preview_layer_btn.clicked.connect(self.apply_layer_to_preview)
        self.render_preview_btn = QPushButton("Render Canvas")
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
        preview_apply_row.addWidget(QLabel("Ratio"))
        preview_apply_row.addWidget(self.preview_ratio_combo)
        preview_apply_row.addWidget(self.apply_preview_layer_btn)
        preview_apply_row.addWidget(self.render_preview_btn)

        right_layout.addWidget(self.preview, 4)
        right_layout.addLayout(preview_apply_row)
        right_layout.addWidget(self.progress_bar)
        right_layout.addWidget(self.queue_table, 3)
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
        # Normalize URL to one concrete video so render won't inherit playlist context.
        item.source_url = self._canonical_single_video_url(item.source_url)
        self.current_preview_item = item
        self.preview.show_item(item)
        remembered_ratio = self.applied_ratio_by_url.get(item.source_url) if item.source_url else None
        self.preview.set_preview_ratio(remembered_ratio or self._selected_preview_ratio())
        remembered_state_json = self.applied_canvas_state_by_url.get(item.source_url) if item.source_url else None
        if remembered_state_json:
            try:
                remembered_state = CanvasState.from_json(remembered_state_json)
                self.preview.apply_canvas_state_overlay(remembered_state, canvas_ratio=remembered_ratio)
            except Exception:
                # Ignore invalid remembered overlay state and continue with stream preview.
                pass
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

    def _on_preview_playback_error(self, _error_text: str) -> None:
        if self._preview_fallback_in_progress:
            return
        if not self.current_preview_item or not self.current_preview_item.source_url:
            return

        source_url = self.current_preview_item.source_url
        cached_path = self._preview_local_cache_by_url.get(source_url)
        if cached_path and cached_path.exists():
            self.preview.load_file(cached_path, auto_play=True)
            self.statusBar().showMessage("Using cached local preview", 3000)
            return

        self._preview_fallback_in_progress = True
        self.statusBar().showMessage("Stream unstable. Downloading local preview...", 5000)
        try:
            preview_path = self.probe_downloader.download_preview_file(
                source_url,
                resolution=int(self.settings["resolution"]),
                cache_dir=self.base_dir / self.settings["download_dir"] / "_preview_cache",
            )
        except Exception as exc:  # noqa: BLE001
            self.statusBar().showMessage(f"Preview fallback failed: {exc}", 6000)
        else:
            self._preview_local_cache_by_url[source_url] = preview_path
            self.preview.load_file(preview_path, auto_play=True)
            self.statusBar().showMessage("Local preview ready", 3000)
        finally:
            self._preview_fallback_in_progress = False

    def queue_selected_items(self, items: list[MediaItem]) -> None:
        ratio = self._selected_preview_ratio()
        state = self.layer_editor_tab.state_with_ratio_override(ratio)
        preset_json = state.to_json()

        queued = 0
        for index, item in enumerate(items, start=1):
            if not item.source_url:
                continue
            output_name = f"{sanitize_filename(item.title)}_layered.mp4"
            payload = {
                "source_url": item.source_url,
                "output": output_name,
                "canvas_state_json": preset_json,
                "index": index,
                "source_title": item.title,
            }
            self.queue_manager.add_task(Task(task_type=TaskType.EDIT_RENDER_CANVAS_FROM_URL, payload=payload))
            queued += 1
        self.statusBar().showMessage(f"Queued {queued} videos for layered render", 3500)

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

    def render_preview_video(self) -> None:
        if not self.current_preview_item:
            self.statusBar().showMessage("Select a video in preview first", 3000)
            return

        source_url = self._canonical_single_video_url(self.current_preview_item.source_url)
        self.current_preview_item.source_url = source_url
        applied_state_json = self.applied_canvas_state_by_url.get(source_url)
        if not applied_state_json:
            self.statusBar().showMessage("Apply layer to preview first, then render", 4000)
            return

        canvas_ratio = self.applied_ratio_by_url.get(source_url) or self._selected_preview_ratio()
        if not canvas_ratio:
            self.statusBar().showMessage("Please choose a ratio before rendering", 3000)
            return

        output_name = f"{sanitize_filename(self.current_preview_item.title)}_canvas.mp4"
        payload = {
            "source_url": source_url,
            "output": output_name,
            "canvas_state_json": applied_state_json,
            "source_title": self.current_preview_item.title,
        }

        # Render only the current preview item in an isolated queue so pending playlist tasks are not processed.
        single_queue = QueueManager()
        single_task = Task(task_type=TaskType.EDIT_RENDER_CANVAS_FROM_URL, payload=payload)
        single_queue.add_task(single_task)
        processor = BatchProcessor(
            queue_manager=single_queue,
            download_dir=self.base_dir / self.settings["download_dir"],
            output_dir=self.base_dir / self.settings["output_dir"],
            quality=self.settings["quality"],
            resolution=int(self.settings["resolution"]),
            channel_limit=int(self.settings["limit_per_channel"]),
            cookies_file=self.settings.get("cookies_file") or None,
        )
        worker = TaskWorker(processor)

        def _on_single_render_finished() -> None:
            if single_task.status.value == "success":
                output_path = (self.base_dir / self.settings["output_dir"] / output_name).resolve()
                if output_path.exists():
                    self.preview.load_file(output_path, auto_play=True)
                self.statusBar().showMessage("Rendered current preview video", 5000)
                return
            self.statusBar().showMessage(f"Render failed: {single_task.message}", 7000)

        worker.signals.finished.connect(_on_single_render_finished)
        self.thread_pool.start(worker)
        output_dir = self.base_dir / self.settings["output_dir"]
        self.statusBar().showMessage(f"Rendering started. Output folder: {output_dir}", 6000)

    def apply_layer_to_preview(self) -> None:
        if not self.current_preview_item:
            self.statusBar().showMessage("Select a video in preview first", 3000)
            return

        source_url = self.current_preview_item.source_url
        canvas_ratio = self._selected_preview_ratio()
        if not canvas_ratio:
            self.statusBar().showMessage("Please choose a ratio before applying preview layer", 3000)
            return

        state = self.layer_editor_tab.state_with_ratio_override(canvas_ratio)
        self.applied_canvas_state_by_url[source_url] = state.to_json()
        self.applied_ratio_by_url[source_url] = canvas_ratio
        self.preview.apply_canvas_state_overlay(state, canvas_ratio=canvas_ratio)
        self.statusBar().showMessage("Layer applied to preview. You can render this applied state now.", 4500)

    def _update_preview_ratio(self) -> None:
        """Update preview overlay layout when ratio combo is changed."""
        selected_ratio = self._selected_preview_ratio()
        self.preview.set_preview_ratio(selected_ratio)

        if self.current_preview_item and self.current_preview_item.source_url:
            source_url = self.current_preview_item.source_url
            if selected_ratio:
                self.applied_ratio_by_url[source_url] = selected_ratio
            elif source_url in self.applied_ratio_by_url:
                del self.applied_ratio_by_url[source_url]

    def add_batch_canvas_tasks(self, folder: str, state: CanvasState) -> None:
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
        preset_json = state.to_json()
        for idx, file_path in enumerate(files, start=1):
            out_name = f"{file_path.stem}_layered.mp4"
            payload = {
                "input": str(file_path),
                "output": out_name,
                "canvas_state_json": preset_json,
                "index": idx,
                "source_title": file_path.stem,
            }
            self.queue_manager.add_task(Task(task_type=TaskType.EDIT_RENDER_CANVAS, payload=payload))
            queued += 1

        self.statusBar().showMessage(f"Added {queued} batch canvas render tasks", 4000)

    def save_canvas_preset(self, state: CanvasState) -> str:
        try:
            state.preset_name = state.preset_name or "preset"
            path = self.preset_manager.save_state(state.preset_name, state)
        except Exception as exc:  # noqa: BLE001
            self.statusBar().showMessage(f"Save preset failed: {exc}", 5000)
            return ""
        self.statusBar().showMessage(f"Preset saved: {path.name}", 3000)
        return str(path)

    def _selected_preview_ratio(self) -> str | None:
        value = str(self.preview_ratio_combo.currentData() or "").strip()
        return None if value.lower() == "" else value

    @staticmethod
    def _canonical_single_video_url(url: str) -> str:
        from urllib.parse import parse_qs, urlparse

        if not url:
            return url
        parsed = urlparse(url)
        host = parsed.netloc.lower()
        if "youtube.com" in host:
            query = parse_qs(parsed.query)
            video_id = (query.get("v") or [""])[0].strip()
            if video_id:
                return f"https://www.youtube.com/watch?v={video_id}"
            return url
        if "youtu.be" in host:
            video_id = parsed.path.strip("/")
            if video_id:
                return f"https://www.youtube.com/watch?v={video_id}"
            return url
        return url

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
        if self._queue_workers_running > 0:
            self.statusBar().showMessage("Queue is already running", 3000)
            return

        pending = self.queue_manager.pending_count()
        if pending <= 0:
            self.statusBar().showMessage("No pending tasks in queue", 3000)
            return

        max_workers = max(1, int(self.settings.get("max_workers", 1)))
        worker_count = min(max_workers, pending)
        self._queue_workers_running = worker_count

        for _ in range(worker_count):
            processor = BatchProcessor(
                queue_manager=self.queue_manager,
                download_dir=self.base_dir / self.settings["download_dir"],
                output_dir=self.base_dir / self.settings["output_dir"],
                quality=self.settings["quality"],
                resolution=int(self.settings["resolution"]),
                channel_limit=int(self.settings["limit_per_channel"]),
                cookies_file=self.settings.get("cookies_file") or None,
            )
            worker = TaskWorker(processor)
            worker.signals.finished.connect(self._on_queue_worker_finished)
            self.thread_pool.start(worker)

        self.statusBar().showMessage(f"Queue started with {worker_count} parallel workers", 5000)

    def _on_queue_worker_finished(self) -> None:
        self._queue_workers_running = max(0, self._queue_workers_running - 1)
        if self._queue_workers_running == 0:
            self.statusBar().showMessage("Queue completed", 5000)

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
        task = next((item for item in self.queue_manager.tasks if item.id == task_id), None)
        if success and task and task.task_type in {
            TaskType.EDIT_RENDER_CANVAS,
            TaskType.EDIT_RENDER_CANVAS_FROM_URL,
        }:
            output_name = str(task.payload.get("output") or "").strip()
            if output_name:
                output_path = (self.base_dir / self.settings["output_dir"] / output_name).resolve()
                if output_path.exists():
                    self.preview.load_file(output_path, auto_play=True)
                    self.statusBar().showMessage(
                        f"{task_id[:8]}: {message}. Preview updated with rendered video",
                        6000,
                    )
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
