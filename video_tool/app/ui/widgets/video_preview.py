from __future__ import annotations

from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QRect, QUrl, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget

from app.models.media_item import MediaItem


class VideoPreview(QWidget):
    playback_error = Signal(str)

    def __init__(self) -> None:
        super().__init__()

        self._media_item: MediaItem | None = None
        self._thumbnail_pixmap: QPixmap | None = None
        self._active_canvas_ratio: str | None = None
        self._canvas_overlay_ratio: str | None = None
        self._active_template_name: str | None = None
        self._base_meta_lines: list[str] = ["No media selected"]
        self._zoom_factor = 1.0
        self._overlay_text_items: list[tuple[QLabel, str]] = []
        self._canvas_overlay_items: list[dict[str, Any]] = []
        self._active_video_layer_rect: tuple[float, float, float, float] | None = None
        self._active_video_scale_mode: str = "fit"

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
        self.video_widget.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, False)
        self.video_widget.setAttribute(Qt.WidgetAttribute.WA_DontCreateNativeAncestors, True)
        self.video_widget.setStyleSheet("background-color: #0f1117; border-radius: 8px;")
        # Default behavior must preserve full source frame (no auto-crop).
        self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        self.player.setVideoOutput(self.video_widget)

        self.poster = QLabel("Load URL and select a video to preview")
        self.poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.poster.setWordWrap(True)
        self.poster.setStyleSheet(
            "background-color: #0f1117;"
            "border: 1px dashed #3f4354;"
            "border-radius: 8px;"
            "padding: 10px;"
            "color: #9ea6bf;"
        )

        self.media_stack = QFrame()
        self.media_stack.setStyleSheet("background-color: #0f1117; border-radius: 8px;")
        self.media_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.media_stack.setMinimumHeight(280)

        self.canvas_viewport = QFrame(self.media_stack)
        self.canvas_viewport.setStyleSheet("background-color: #0f1117; border-radius: 8px;")

        self.poster.setParent(self.canvas_viewport)
        self.video_widget.setParent(self.canvas_viewport)
        self.video_widget.hide()

        self.overlay_layer = QWidget(self.media_stack)
        self.overlay_layer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.overlay_layer.setStyleSheet("background: transparent;")
        self.overlay_layer.raise_()

        self.canvas_mask = QWidget(self.overlay_layer)
        self.canvas_mask.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.canvas_mask.setStyleSheet("background-color: rgba(0, 0, 0, 110);")
        self.canvas_mask.hide()

        self.canvas_border = QFrame(self.overlay_layer)
        self.canvas_border.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.canvas_border.setStyleSheet(
            "border: 2px solid rgba(240, 242, 247, 0.95);"
            "background: transparent;"
            "border-radius: 8px;"
        )
        self.canvas_border.hide()

        self.overlay_box = QFrame(self.overlay_layer)
        self.overlay_box.setStyleSheet("background-color: rgba(0, 0, 0, 80);")
        self.overlay_box.hide()

        panel_layout.addWidget(self.media_stack)

        preview_tools = QHBoxLayout()
        preview_tools.setSpacing(8)

        zoom_label = QLabel("Zoom")
        zoom_label.setStyleSheet("color: #c6cbe0;")
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(50, 200)
        self.zoom_slider.setValue(100)
        self.zoom_slider.valueChanged.connect(self._on_zoom_changed)
        self.zoom_value_label = QLabel("100%")
        self.zoom_value_label.setStyleSheet("color: #c6cbe0;")

        size_label = QLabel("Preview Size")
        size_label.setStyleSheet("color: #c6cbe0;")
        self.preview_size_slider = QSlider(Qt.Orientation.Horizontal)
        self.preview_size_slider.setRange(240, 700)
        self.preview_size_slider.setValue(320)
        self.preview_size_slider.valueChanged.connect(self._on_preview_size_changed)

        preview_tools.addWidget(zoom_label)
        preview_tools.addWidget(self.zoom_slider)
        preview_tools.addWidget(self.zoom_value_label)
        preview_tools.addSpacing(8)
        preview_tools.addWidget(size_label)
        preview_tools.addWidget(self.preview_size_slider)
        panel_layout.addLayout(preview_tools)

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

    def set_preview_ratio(self, ratio_text: str | None) -> None:
        # When canvas overlay is active, keep layout ratio from that overlay state.
        if self._active_template_name == "canvas-preview":
            self._refresh_meta_label()
            return
        self._active_canvas_ratio = ratio_text or None
        self._layout_overlays()
        self._refresh_meta_label()

    def _on_zoom_changed(self, value: int) -> None:
        self._zoom_factor = max(0.5, value / 100.0)
        self.zoom_value_label.setText(f"{value}%")
        self._layout_overlays()

    def _on_preview_size_changed(self, value: int) -> None:
        self.media_stack.setMinimumHeight(value)
        self._layout_overlays()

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
        self._active_template_name = None
        self.clear_template_overlay()
        self._layout_overlays()

        self._base_meta_lines = [
            "Selected Media",
            f"Title: {item.title}",
            f"Uploader: {item.uploader}",
            f"Duration: {item.duration_label}",
            f"URL: {item.source_url}",
        ]
        self._refresh_meta_label()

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

    def load_file(self, file_path: str | Path, auto_play: bool = False) -> None:
        local_path = str(Path(file_path).resolve())
        self.player.setSource(QUrl.fromLocalFile(local_path))
        self.video_widget.show()
        self.poster.hide()
        self.play_btn.setEnabled(True)
        self._layout_overlays()
        if auto_play:
            self.player.play()

    def apply_template_overlay(self, template_name: str, template: dict, canvas_ratio: str | None = None) -> None:
        self.clear_template_overlay()
        self._active_template_name = template_name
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

        self._refresh_meta_label()

        # Force visual update
        self.overlay_layer.update()
        self.media_stack.update()

    def clear_template_overlay(self) -> None:
        for label, _ in self._overlay_text_items:
            label.hide()
            label.deleteLater()
        self._overlay_text_items.clear()
        self.overlay_box.hide()
        self.clear_canvas_overlay()

    def apply_canvas_state_overlay(self, state, canvas_ratio: str | None = None) -> None:
        self.clear_canvas_overlay()
        self._active_template_name = "canvas-preview"
        self._canvas_overlay_ratio = canvas_ratio or getattr(state.config, "ratio", None)
        self._active_video_layer_rect = None
        self._active_video_scale_mode = "fit"

        # Render canvas background
        if state.config.bg_type == "color" and state.config.bg_value:
            bg_frame = QFrame(self.overlay_layer)
            bg_frame.setStyleSheet(
                "border: 0px;"
                f"background-color: {state.config.bg_value};"
            )
            bg_frame.show()
            bg_item = {
                "x": 0.0,
                "y": 0.0,
                "w": 1.0,
                "h": 1.0,
                "kind": "background",
                "widget": bg_frame,
                "z_index": -999,
            }
            self._canvas_overlay_items.append(bg_item)

        # Use the first visible video layer as the source-video viewport in preview mode.
        for layer in sorted(state.layers, key=lambda item: item.z_index):
            if layer.visible and layer.layer_type == "video":
                self._active_video_layer_rect = (
                    float(layer.x),
                    float(layer.y),
                    float(layer.w),
                    float(layer.h),
                )
                self._active_video_scale_mode = str(layer.scale_mode or "fit").strip().lower()
                break

        for layer in sorted(state.layers, key=lambda item: item.z_index):
            if not layer.visible or layer.layer_type == "video":
                continue

            item: dict[str, Any] = {
                "x": float(layer.x),
                "y": float(layer.y),
                "w": float(layer.w),
                "h": float(layer.h),
            }

            if layer.layer_type == "text":
                label = QLabel(layer.text_content.strip() or "TEXT", self.overlay_layer)
                label.setWordWrap(True)
                align_mode = str(layer.text_align or "center").lower()
                if align_mode == "left":
                    label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
                elif align_mode == "right":
                    label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                else:
                    label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
                fg = layer.font_color or "#ffffff"
                bg = layer.text_bg_color or "transparent"
                weight = "700" if bool(layer.font_bold) else "400"
                italic = "italic" if bool(getattr(layer, "font_italic", False)) else "normal"
                family = layer.font_family or "Arial"
                label.setStyleSheet(
                    "border: 0px;"
                    f"color: {fg};"
                    f"background-color: {bg};"
                    f"font-weight: {weight};"
                    f"font-style: {italic};"
                    f"font-family: '{family}';"
                )
                label.setWindowOpacity(float(max(0.0, min(1.0, layer.opacity))))
                label.show()
                item["kind"] = "text"
                item["widget"] = label
                item["base_style"] = label.styleSheet()
                item["font_size_norm"] = float(max(0.01, layer.font_size_norm))
                item["opacity"] = float(max(0.0, min(1.0, layer.opacity)))
                self._canvas_overlay_items.append(item)
                continue

            if layer.layer_type == "shape":
                frame = QFrame(self.overlay_layer)
                color = layer.shape_color or "#ffffff"
                alpha = max(0.0, min(1.0, layer.opacity))
                frame.setStyleSheet(
                    "border: 0px;"
                    f"background-color: {color};"
                )
                frame.setWindowOpacity(alpha)
                frame.show()
                item["kind"] = "shape"
                item["widget"] = frame
                self._canvas_overlay_items.append(item)
                continue

            if layer.layer_type == "image":
                placeholder = QLabel("IMAGE", self.overlay_layer)
                placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
                placeholder.setStyleSheet(
                    "color: #e8edff;"
                    "background-color: rgba(40, 52, 79, 180);"
                    "border: 1px solid rgba(190, 206, 255, 190);"
                    "border-radius: 4px;"
                )
                placeholder.show()
                item["kind"] = "image"
                item["widget"] = placeholder
                self._canvas_overlay_items.append(item)

        self._layout_overlays()
        self._refresh_meta_label()

    def clear_canvas_overlay(self) -> None:
        for item in self._canvas_overlay_items:
            widget = item.get("widget")
            if isinstance(widget, QWidget):
                widget.hide()
                widget.deleteLater()
        self._canvas_overlay_items.clear()
        self._canvas_overlay_ratio = None
        self._active_video_layer_rect = None
        self._active_video_scale_mode = "fit"

    def clear_active_template_name(self) -> None:
        self._active_template_name = None
        self.clear_canvas_overlay()
        self._refresh_meta_label()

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
        error_text = self.player.errorString()
        self.poster.setText(f"Playback error: {error_text}")
        self.playback_error.emit(error_text)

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

        content_rect = self.media_stack.rect().adjusted(6, 6, -6, -6)
        if content_rect.width() <= 0 or content_rect.height() <= 0:
            return

        ratio_for_layout = self._canvas_overlay_ratio if self._active_template_name == "canvas-preview" else self._active_canvas_ratio
        canvas_rect = self._canvas_rect_for_ratio(content_rect, ratio_for_layout)
        self.canvas_viewport.setGeometry(canvas_rect)

        viewport_rect = QRect(0, 0, max(1, canvas_rect.width()), max(1, canvas_rect.height()))
        media_rect = self._zoomed_media_rect(viewport_rect)
        if self._active_video_layer_rect:
            lx, ly, lw, lh = self._active_video_layer_rect
            layer_x = int(lx * canvas_rect.width())
            layer_y = int(ly * canvas_rect.height())
            layer_w = max(2, int(lw * canvas_rect.width()))
            layer_h = max(2, int(lh * canvas_rect.height()))
            media_rect = QRect(layer_x, layer_y, layer_w, layer_h)

            if self._active_video_scale_mode in {"fill", "crop"}:
                self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatioByExpanding)
            elif self._active_video_scale_mode == "stretch":
                self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.IgnoreAspectRatio)
            else:
                self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
        else:
            self.video_widget.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)

        self.poster.setGeometry(media_rect)
        self.video_widget.setGeometry(media_rect)
        self._apply_thumbnail()

        if canvas_rect == content_rect:
            self.canvas_mask.hide()
            self.canvas_border.hide()
        else:
            self.canvas_mask.setGeometry(content_rect)
            self.canvas_mask.show()
            self.canvas_border.setGeometry(canvas_rect)
            self.canvas_border.show()

        self.canvas_mask.raise_()
        self.canvas_border.raise_()
        self.overlay_box.raise_()
        self.overlay_layer.raise_()
        self.video_widget.lower()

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
            label.raise_()

        for item in self._canvas_overlay_items:
            widget = item.get("widget")
            if not isinstance(widget, QWidget):
                continue

            x = canvas_rect.x() + int(item["x"] * canvas_rect.width())
            y = canvas_rect.y() + int(item["y"] * canvas_rect.height())
            w = max(2, int(item["w"] * canvas_rect.width()))
            h = max(2, int(item["h"] * canvas_rect.height()))
            widget.setGeometry(x, y, w, h)

            if item.get("kind") == "text":
                font_px = max(10, int(float(item.get("font_size_norm", 0.05)) * canvas_rect.height()))
                base_style = str(item.get("base_style") or widget.styleSheet())
                widget.setStyleSheet(base_style + f"font-size: {font_px}px;")

            widget.raise_()

    def _refresh_meta_label(self) -> None:
        lines = list(self._base_meta_lines)
        lines.append(f"View mode: Fit (no auto-crop) | Zoom: {int(self._zoom_factor * 100)}%")
        if self._active_template_name:
            active_ratio = self._canvas_overlay_ratio if self._active_template_name == "canvas-preview" else self._active_canvas_ratio
            ratio_text = f" (Ratio: {active_ratio})" if active_ratio else ""
            lines.append(f"Active layer: {self._active_template_name}{ratio_text}")
        elif self._active_canvas_ratio:
            lines.append(f"Preview ratio: {self._active_canvas_ratio}")
        self.meta_label.setText("\n".join(lines))

    def _zoomed_media_rect(self, canvas_rect: QRect) -> QRect:
        viewport_w = max(1, canvas_rect.width())
        viewport_h = max(1, canvas_rect.height())
        zoom_w = int(viewport_w * self._zoom_factor)
        zoom_h = int(viewport_h * self._zoom_factor)
        x = (viewport_w - zoom_w) // 2
        y = (viewport_h - zoom_h) // 2
        return QRect(x, y, zoom_w, zoom_h)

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

