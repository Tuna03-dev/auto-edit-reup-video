from __future__ import annotations

from PySide6.QtCore import QByteArray, QRect, QUrl, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from app.models.media_item import MediaItem


class VideoPreview(QWidget):
    def __init__(self) -> None:
        super().__init__()

        self._media_item: MediaItem | None = None
        self._thumbnail_pixmap: QPixmap | None = None
        self._active_canvas_ratio: str | None = None
        self._overlay_text_items: list[tuple[QLabel, str]] = []

        self.network = QNetworkAccessManager(self)
        self.network.finished.connect(self._on_thumbnail_reply)

        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        panel = QFrame()
        panel.setStyleSheet(
            "QFrame {"
            "background-color: #1f2128;"
            "border: 1px solid #2e313d;"
            "border-radius: 10px;"
            "}"
        )
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(14, 14, 14, 14)
        panel_layout.setSpacing(10)

        header = QLabel("Preview")
        header.setStyleSheet("color: #d5d9e6; font-weight: 600; font-size: 14px;")
        panel_layout.addWidget(header)

        self.video_widget = QVideoWidget()
        self.video_widget.setMinimumHeight(250)
        self.video_widget.setStyleSheet("background-color: #0f1117; border-radius: 8px;")
        self.player.setVideoOutput(self.video_widget)

        self.poster = QLabel("Load URL and select a video to preview")
        self.poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.poster.setWordWrap(True)
        self.poster.setMinimumHeight(250)
        self.poster.setStyleSheet(
            "background-color: #0f1117;"
            "border: 1px dashed #3f4354;"
            "border-radius: 8px;"
            "padding: 10px;"
            "color: #9ea6bf;"
        )

        self.media_stack = QFrame()
        stack_layout = QVBoxLayout(self.media_stack)
        stack_layout.setContentsMargins(0, 0, 0, 0)
        stack_layout.addWidget(self.poster)
        stack_layout.addWidget(self.video_widget)
        self.video_widget.hide()

        self.overlay_layer = QWidget(self.media_stack)
        self.overlay_layer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.overlay_layer.setStyleSheet("background: transparent;")
        self.overlay_layer.raise_()

        self.overlay_box = QFrame(self.overlay_layer)
        self.overlay_box.setStyleSheet("background-color: rgba(0, 0, 0, 80);")
        self.overlay_box.hide()

        panel_layout.addWidget(self.media_stack)

        controls = QHBoxLayout()
        controls.setSpacing(8)

        self.play_btn = QPushButton("Play")
        self.play_btn.setEnabled(False)
        self.play_btn.clicked.connect(self._toggle_play)
        self.play_btn.setFixedHeight(28)
        self.play_btn.setFixedWidth(60)
        self.play_btn.setStyleSheet("font-size: 12px; padding: 2px 8px;")

        self.timeline = QSlider(Qt.Orientation.Horizontal)
        self.timeline.setRange(0, 0)
        self.timeline.sliderMoved.connect(self.player.setPosition)

        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setStyleSheet("color: #c6cbe0;")

        controls.addWidget(self.play_btn)
        controls.addWidget(self.timeline, 1)
        controls.addWidget(self.time_label)
        panel_layout.addLayout(controls)

        self.meta_label = QLabel("No media selected")
        self.meta_label.setWordWrap(True)
        self.meta_label.setStyleSheet(
            "background-color: #171922;"
            "border: 1px solid #2e313d;"
            "border-radius: 8px;"
            "padding: 8px;"
            "color: #d5d9e6;"
        )
        panel_layout.addWidget(self.meta_label)

        root.addWidget(panel)

        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.playbackStateChanged.connect(self._on_state_changed)
        self.player.errorOccurred.connect(self._on_player_error)

    def show_item(self, item: MediaItem) -> None:
        self._media_item = item
        self.player.stop()
        self.poster.show()
        self.video_widget.hide()
        self.play_btn.setEnabled(False)
        self.timeline.setValue(0)
        self.timeline.setRange(0, 0)
        self.time_label.setText("00:00 / 00:00")
        self._active_canvas_ratio = None
        self.clear_template_overlay()
        self._layout_overlays()

        lines = [
            "Selected Media",
            f"Title: {item.title}",
            f"Uploader: {item.uploader}",
            f"Duration: {item.duration_label}",
            f"URL: {item.source_url}",
        ]
        self.meta_label.setText("\n".join(lines))

        if item.thumbnail_url:
            self.poster.setText("Loading thumbnail...")
            request = QNetworkRequest(QUrl(item.thumbnail_url))
            self.network.get(request)
        else:
            self.poster.setText("No thumbnail available")

    def load_stream(self, stream_url: str, auto_play: bool = False) -> None:
        self.player.setSource(QUrl(stream_url))
        self.video_widget.show()
        self.poster.hide()
        self.play_btn.setEnabled(True)
        self._layout_overlays()
        if auto_play:
            self.player.play()

    def apply_template_overlay(self, template_name: str, template: dict, canvas_ratio: str | None = None) -> None:
        self.clear_template_overlay()
        self._active_canvas_ratio = canvas_ratio or str(template.get("canvas_ratio", "")).strip() or None

        layers = template.get("layers", []) if isinstance(template, dict) else []
        for layer in layers:
            if not isinstance(layer, dict):
                continue
            layer_type = str(layer.get("type", "")).lower()
            position = str(layer.get("position", "top-left")).lower()

            if layer_type == "text":
                text = str(layer.get("text", "")).strip()
                if not text:
                    continue
                label = QLabel(text, self.overlay_layer)
                label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                label.setStyleSheet(
                    "color: white; background-color: rgba(0, 0, 0, 115);"
                    "padding: 6px 10px; border-radius: 6px; font-size: 14px;"
                )
                label.show()
                self._overlay_text_items.append((label, position))

            if layer_type == "box":
                self.overlay_box.show()

        self._layout_overlays()
        
        # Add ratio info to metadata
        ratio_text = f" (Ratio: {self._active_canvas_ratio})" if self._active_canvas_ratio else ""
        self.meta_label.setText(self.meta_label.text().split("\nActive layer:")[0] + f"\nActive layer: {template_name}{ratio_text}")
        
        # Force visual update
        self.overlay_layer.update()
        self.media_stack.update()

    def clear_template_overlay(self) -> None:
        for label, _ in self._overlay_text_items:
            label.hide()
            label.deleteLater()
        self._overlay_text_items.clear()
        self.overlay_box.hide()

    def _toggle_play(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _on_duration_changed(self, duration: int) -> None:
        self.timeline.setRange(0, duration)
        self._update_time_label(self.player.position(), duration)

    def _on_position_changed(self, position: int) -> None:
        if not self.timeline.isSliderDown():
            self.timeline.setValue(position)
        self._update_time_label(position, self.player.duration())

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        self.play_btn.setText("Pause" if state == QMediaPlayer.PlaybackState.PlayingState else "Play")

    def _on_player_error(self) -> None:
        if self.player.error() == QMediaPlayer.Error.NoError:
            return
        self.poster.show()
        self.video_widget.hide()
        self.poster.setText(f"Playback error: {self.player.errorString()}")

    def _on_thumbnail_reply(self, reply: QNetworkReply) -> None:
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.poster.setText("Cannot load thumbnail")
            reply.deleteLater()
            return

        raw = reply.readAll()
        image_data = bytes(QByteArray(raw))

        pixmap = QPixmap()
        if pixmap.loadFromData(image_data):
            self._thumbnail_pixmap = pixmap
            self._apply_thumbnail()
        else:
            self.poster.setText("Thumbnail format is not supported")

        reply.deleteLater()

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._apply_thumbnail()
        self._layout_overlays()

    def _apply_thumbnail(self) -> None:
        if not self._thumbnail_pixmap:
            return
        scaled = self._thumbnail_pixmap.scaled(
            self.poster.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.poster.setPixmap(scaled)

    @staticmethod
    def _format_msec(value: int) -> str:
        total_sec = max(0, value // 1000)
        minutes, seconds = divmod(total_sec, 60)
        hours, minutes = divmod(minutes, 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def _update_time_label(self, position: int, duration: int) -> None:
        self.time_label.setText(f"{self._format_msec(position)} / {self._format_msec(duration)}")

    def _layout_overlays(self) -> None:
        self.overlay_layer.setGeometry(self.media_stack.rect())

        # Use poster rect if video is not playing, otherwise use video widget rect
        if self.video_widget.isVisible():
            content_rect = self.video_widget.geometry()
        else:
            content_rect = self.poster.geometry()
            
        if content_rect.width() <= 0 or content_rect.height() <= 0:
            return

        canvas_rect = self._canvas_rect_for_ratio(content_rect, self._active_canvas_ratio)
        margin = 12

        if self.overlay_box.isVisible():
            self.overlay_box.setGeometry(
                canvas_rect.x(),
                canvas_rect.y(),
                canvas_rect.width(),
                min(80, canvas_rect.height() // 3),
            )

        for label, position in self._overlay_text_items:
            label_width = max(120, canvas_rect.width() - (margin * 2))
            label.setFixedWidth(label_width)
            font_px = max(11, int(canvas_rect.height() * 0.05))
            pad_px = max(3, int(canvas_rect.height() * 0.012))
            radius_px = max(4, int(canvas_rect.height() * 0.01))
            label.setStyleSheet(
                "color: white; background-color: rgba(0, 0, 0, 115);"
                f"padding: {pad_px}px {pad_px + 4}px; border-radius: {radius_px}px; font-size: {font_px}px;"
            )
            label.adjustSize()

            x, y = self._label_xy(position, canvas_rect, label.width(), label.height(), margin)
            label.move(x, y)

    @staticmethod
    def _label_xy(position: str, rect, label_w: int, label_h: int, margin: int) -> tuple[int, int]:
        pos = position.lower()
        if pos == "top-right":
            return rect.x() + rect.width() - label_w - margin, rect.y() + margin
        if pos == "bottom-left":
            return rect.x() + margin, rect.y() + rect.height() - label_h - margin
        if pos == "bottom-right":
            return rect.x() + rect.width() - label_w - margin, rect.y() + rect.height() - label_h - margin
        if pos == "top-center":
            return rect.x() + (rect.width() - label_w) // 2, rect.y() + margin
        if pos == "bottom-center":
            return rect.x() + (rect.width() - label_w) // 2, rect.y() + rect.height() - label_h - margin
        if pos == "center":
            return rect.x() + (rect.width() - label_w) // 2, rect.y() + (rect.height() - label_h) // 2
        return rect.x() + margin, rect.y() + margin

    @staticmethod
    def _canvas_rect_for_ratio(video_rect, ratio_text: str | None):
        """Calculate the canvas rect with aspect ratio padding."""
        if not ratio_text:
            return video_rect
        ratio = VideoPreview._ratio_to_float(ratio_text)
        if ratio <= 0:
            return video_rect

        video_w = video_rect.width()
        video_h = video_rect.height()
        current_ratio = video_w / max(1, video_h)
        
        if current_ratio > ratio:
            # Video is wider than target ratio - reduce width
            target_w = int(video_h * ratio)
            left_pad = (video_w - target_w) // 2
            return QRect(
                video_rect.x() + left_pad,
                video_rect.y(),
                target_w,
                video_h,
            )
        else:
            # Video is taller than target ratio - reduce height
            target_h = int(video_w / ratio)
            top_pad = (video_h - target_h) // 2
            return QRect(
                video_rect.x(),
                video_rect.y() + top_pad,
                video_w,
                target_h,
            )

    @staticmethod
    def _ratio_to_float(value: str) -> float:
        text = value.strip()
        if not text:
            return 0.0
        if ":" in text:
            left, right = text.split(":", maxsplit=1)
            try:
                return float(left) / float(right)
            except (ValueError, ZeroDivisionError):
                return 0.0
        try:
            return float(text)
        except ValueError:
            return 0.0

