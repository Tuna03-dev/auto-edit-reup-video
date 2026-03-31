from __future__ import annotations

from uuid import uuid4
from typing import Callable

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.core.layer_model import CanvasConfig, CanvasState, LayerItem, make_default_video_layer


RATIO_TO_SIZE: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}

VIDEO_RATIO_OPTIONS: dict[str, float | None] = {
    "Canvas": None,
    "9:16": 9 / 16,
    "16:9": 16 / 9,
    "1:1": 1.0,
    "4:5": 4 / 5,
}


class _CanvasPreviewSurface(QWidget):
    def __init__(
        self,
        on_select_layer: Callable[[str | None], None],
        on_move_layer: Callable[[str, float, float], None],
    ) -> None:
        super().__init__()
        self._state: CanvasState | None = None
        self._selected_layer_id: str | None = None
        self._on_select_layer = on_select_layer
        self._on_move_layer = on_move_layer
        self._dragging_layer_id: str | None = None
        self._drag_start_x = 0.0
        self._drag_start_y = 0.0
        self._drag_layer_x = 0.0
        self._drag_layer_y = 0.0
        self.setMinimumHeight(360)

    def set_preview_state(self, state: CanvasState, selected_layer_id: str | None) -> None:
        self._state = state
        self._selected_layer_id = selected_layer_id
        self.update()

    def paintEvent(self, _event) -> None:  # type: ignore[override]
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#20242f"))

        if not self._state:
            return

        canvas_rect = self._fit_canvas_rect(self._state.config.width_px, self._state.config.height_px)
        painter.fillRect(canvas_rect, self._bg_color())
        painter.setPen(QPen(QColor("#4a546e"), 1, Qt.PenStyle.DashLine))
        painter.drawRect(canvas_rect)

        painter.save()
        painter.setClipRect(canvas_rect)

        for layer in sorted(self._state.layers, key=lambda item: item.z_index):
            if not layer.visible:
                continue
            rect = self._layer_rect(canvas_rect, layer)
            opacity = max(0.0, min(1.0, layer.opacity))

            if layer.layer_type == "video":
                painter.setPen(QPen(QColor("#7aa2f7"), 1))
                fill = QColor("#112239")
                fill.setAlphaF(max(0.25, opacity))
                painter.fillRect(rect, fill)
                painter.drawRect(rect)
                painter.setPen(QColor("#b9d0ff"))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "VIDEO")

            elif layer.layer_type == "image":
                painter.setPen(QPen(QColor("#b18cff"), 1))
                fill = QColor("#3a2b57")
                fill.setAlphaF(max(0.25, opacity))
                painter.fillRect(rect, fill)
                painter.drawRect(rect)
                painter.setPen(QColor("#e2d7ff"))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "IMAGE")

            elif layer.layer_type == "text":
                if layer.text_bg_color:
                    bg = QColor(layer.text_bg_color)
                    bg.setAlphaF(max(0.0, min(1.0, layer.text_bg_opacity)))
                    painter.fillRect(rect, bg)
                painter.setPen(QColor(layer.font_color if layer.font_color else "#ffffff"))
                font = QFont(layer.font_family or "Arial", max(9, int(layer.font_size_norm * canvas_rect.height())))
                font.setBold(bool(layer.font_bold))
                font.setItalic(bool(getattr(layer, "font_italic", False)))
                painter.setFont(font)
                content = layer.text_content.strip() or "TEXT"
                align_mode = str(layer.text_align or "center").lower()
                if align_mode == "left":
                    align_flag = Qt.AlignmentFlag.AlignLeft
                elif align_mode == "right":
                    align_flag = Qt.AlignmentFlag.AlignRight
                else:
                    align_flag = Qt.AlignmentFlag.AlignHCenter
                painter.drawText(
                    rect.adjusted(6, 4, -6, -4),
                    align_flag | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
                    content,
                )

            elif layer.layer_type == "shape":
                color = QColor(layer.shape_color if layer.shape_color else "#ffffff")
                color.setAlphaF(opacity)
                painter.fillRect(rect, color)

            if layer.id == self._selected_layer_id:
                self._draw_selected_outline(painter, rect)

        painter.restore()

    def _fit_canvas_rect(self, canvas_w: int, canvas_h: int) -> QRectF:
        margin = 20.0
        avail_w = max(10.0, self.width() - (margin * 2))
        avail_h = max(10.0, self.height() - (margin * 2))
        ratio = canvas_w / max(1.0, float(canvas_h))

        draw_w = avail_w
        draw_h = draw_w / ratio
        if draw_h > avail_h:
            draw_h = avail_h
            draw_w = draw_h * ratio

        x = (self.width() - draw_w) / 2
        y = (self.height() - draw_h) / 2
        return QRectF(x, y, draw_w, draw_h)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if not self._state:
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return

        canvas_rect = self._fit_canvas_rect(self._state.config.width_px, self._state.config.height_px)
        layer = self._hit_test(event.position().x(), event.position().y(), canvas_rect)
        if not layer:
            self._dragging_layer_id = None
            self._on_select_layer(None)
            return

        self._on_select_layer(layer.id)
        self._dragging_layer_id = layer.id
        self._drag_start_x = float(event.position().x())
        self._drag_start_y = float(event.position().y())
        self._drag_layer_x = layer.x
        self._drag_layer_y = layer.y

    def mouseMoveEvent(self, event) -> None:  # type: ignore[override]
        if not self._state or not self._dragging_layer_id:
            return

        canvas_rect = self._fit_canvas_rect(self._state.config.width_px, self._state.config.height_px)
        if canvas_rect.width() <= 1 or canvas_rect.height() <= 1:
            return

        dx_norm = (float(event.position().x()) - self._drag_start_x) / canvas_rect.width()
        dy_norm = (float(event.position().y()) - self._drag_start_y) / canvas_rect.height()
        next_x = self._drag_layer_x + dx_norm
        next_y = self._drag_layer_y + dy_norm
        self._on_move_layer(self._dragging_layer_id, next_x, next_y)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging_layer_id = None

    def _hit_test(self, x: float, y: float, canvas_rect: QRectF) -> LayerItem | None:
        if not self._state:
            return None
        layers = sorted(self._state.layers, key=lambda item: item.z_index, reverse=True)
        for layer in layers:
            if not layer.visible:
                continue
            rect = self._layer_rect(canvas_rect, layer)
            if rect.contains(x, y):
                return layer
        return None

    def _layer_rect(self, canvas_rect: QRectF, layer: LayerItem) -> QRectF:
        x = canvas_rect.x() + (layer.x * canvas_rect.width())
        y = canvas_rect.y() + (layer.y * canvas_rect.height())
        w = max(2.0, layer.w * canvas_rect.width())
        h = max(2.0, layer.h * canvas_rect.height())
        return QRectF(x, y, w, h)

    def _draw_selected_outline(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(QPen(QColor("#534AB7"), 2, Qt.PenStyle.DashLine))
        painter.drawRect(rect)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#534AB7"))
        hs = 4.0
        points = [
            rect.topLeft(),
            rect.topRight(),
            rect.bottomLeft(),
            rect.bottomRight(),
            rect.center(),
        ]
        for pt in points:
            painter.drawRect(QRectF(pt.x() - hs, pt.y() - hs, hs * 2, hs * 2))

    def _bg_color(self) -> QColor:
        if not self._state:
            return QColor("#000000")
        cfg = self._state.config
        if cfg.bg_type == "color":
            color = QColor(cfg.bg_value)
            return color if color.isValid() else QColor("#000000")
        if cfg.bg_type == "image":
            return QColor("#293247")
        return QColor("#2f2f2f")


class CanvasEditor(QWidget):
    def __init__(self) -> None:
        super().__init__()

        self.state = CanvasState(
            config=CanvasConfig(ratio="9:16", width_px=1080, height_px=1920, bg_type="color", bg_value="#000000"),
            layers=[make_default_video_layer()],
            preset_name="default_9x16",
        )
        self._selected_layer_id: str | None = None
        self._updating_property_fields = False
        self._updating_video_layout_fields = False

        root = QHBoxLayout(self)
        root.setSpacing(12)

        left_panel = QFrame()
        left_panel.setMinimumWidth(220)
        left_layout = QVBoxLayout(left_panel)

        self.preset_name_input = QLineEdit(self.state.preset_name or "")
        self.ratio_combo = QComboBox()
        self.ratio_combo.addItems(["9:16", "16:9", "1:1", "4:5", "Custom"])
        self.ratio_combo.currentTextChanged.connect(self._on_ratio_changed)

        self.bg_type_combo = QComboBox()
        self.bg_type_combo.addItems(["color", "image", "video_blur"])
        self.bg_type_combo.currentTextChanged.connect(self._on_bg_type_changed)
        self.bg_value_input = QLineEdit(self.state.config.bg_value)
        self.bg_value_input.textChanged.connect(lambda _text: self._refresh_preview_info())

        self.width_input = QSpinBox()
        self.width_input.setRange(64, 7680)
        self.width_input.setValue(self.state.config.width_px)
        self.width_input.valueChanged.connect(lambda _value: self._refresh_preview_info())
        self.height_input = QSpinBox()
        self.height_input.setRange(64, 7680)
        self.height_input.setValue(self.state.config.height_px)
        self.height_input.valueChanged.connect(lambda _value: self._refresh_preview_info())
        self.fps_input = QSpinBox()
        self.fps_input.setRange(1, 120)
        self.fps_input.setValue(self.state.config.fps)
        self.fps_input.valueChanged.connect(lambda _value: self._refresh_preview_info())

        config_form = QFormLayout()
        config_form.addRow("Preset", self.preset_name_input)
        config_form.addRow("Ratio", self.ratio_combo)
        config_form.addRow("Bg type", self.bg_type_combo)
        config_form.addRow("Bg value", self.bg_value_input)
        left_layout.addLayout(config_form)

        left_layout.addWidget(QLabel("Video Layout"))
        self.video_position_combo = QComboBox()
        self.video_position_combo.addItems(
            [
                "center",
                "top-center",
                "bottom-center",
                "left-center",
                "right-center",
                "top-left",
                "top-right",
                "bottom-left",
                "bottom-right",
            ]
        )

        self.video_ratio_combo = QComboBox()
        self.video_ratio_combo.addItems(list(VIDEO_RATIO_OPTIONS.keys()))
        self.video_ratio_combo.currentTextChanged.connect(lambda _v: self._on_video_layout_edited())

        self.video_fill_input = QDoubleSpinBox()
        self.video_fill_input.setRange(10.0, 100.0)
        self.video_fill_input.setValue(100.0)
        self.video_fill_input.setSingleStep(5.0)
        self.video_fill_input.setSuffix(" %")

        self.video_scale_mode_combo = QComboBox()
        self.video_scale_mode_combo.addItems(["fit", "fill", "stretch", "crop"])

        video_layout_form = QFormLayout()
        video_layout_form.addRow("Position", self.video_position_combo)
        video_layout_form.addRow("Video ratio", self.video_ratio_combo)
        video_layout_form.addRow("Size in canvas", self.video_fill_input)
        video_layout_form.addRow("Scale mode", self.video_scale_mode_combo)
        left_layout.addLayout(video_layout_form)

        self.layer_list = QListWidget()
        self.layer_list.currentItemChanged.connect(self._on_layer_selected)
        left_layout.addWidget(QLabel("Layers"))
        left_layout.addWidget(self.layer_list)

        layer_buttons = QGridLayout()
        add_video_btn = QPushButton("+ Video")
        add_video_btn.clicked.connect(self._add_video_layer)
        add_text_btn = QPushButton("+ Text")
        add_text_btn.clicked.connect(self._add_text_layer)
        add_shape_btn = QPushButton("+ Shape")
        add_shape_btn.clicked.connect(self._add_shape_layer)
        remove_btn = QPushButton("Remove")
        remove_btn.clicked.connect(self._remove_layer)
        up_btn = QPushButton("Bring Front")
        up_btn.clicked.connect(lambda: self._move_layer(1))
        down_btn = QPushButton("Send Back")
        down_btn.clicked.connect(lambda: self._move_layer(-1))

        layer_buttons.addWidget(add_video_btn, 0, 0)
        layer_buttons.addWidget(add_text_btn, 0, 1)
        layer_buttons.addWidget(add_shape_btn, 1, 0)
        layer_buttons.addWidget(remove_btn, 1, 1)
        layer_buttons.addWidget(up_btn, 2, 0)
        layer_buttons.addWidget(down_btn, 2, 1)
        left_layout.addLayout(layer_buttons)

        center_panel = QFrame()
        center_layout = QVBoxLayout(center_panel)
        self.preview_surface = _CanvasPreviewSurface(self._on_canvas_layer_selected, self._on_canvas_layer_moved)
        self.preview_summary = QLabel()
        self.preview_summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_summary.setStyleSheet("color: #b8bfd8; font-size: 12px;")
        center_layout.addWidget(QLabel("Canvas Preview"))
        center_layout.addWidget(self.preview_surface, 1)
        center_layout.addWidget(self.preview_summary)

        right_panel = QFrame()
        right_panel.setMinimumWidth(260)
        right_layout = QVBoxLayout(right_panel)
        right_layout.addWidget(QLabel("Layer Properties"))

        self.layer_type_label = QLabel("No layer selected")
        right_layout.addWidget(self.layer_type_label)

        self.opacity_input = QLineEdit("1.0")
        self.scale_mode_combo = QComboBox()
        self.scale_mode_combo.addItems(["fit", "fill", "stretch", "crop"])
        self.font_family_combo = QComboBox()
        self.font_family_combo.addItems(
            [
                "Arial",
                "Tahoma",
                "Times New Roman",
                "Calibri",
                "Verdana",
                "Segoe UI",
                "Cambria",
                "Georgia",
                "Trebuchet MS",
                "Impact",
                "Consolas",
                "Courier New",
                "Palatino Linotype",
                "Garamond",
                "Century Gothic",
                "Franklin Gothic Medium",
                "Book Antiqua",
                "Lucida Sans Unicode",
                "Comic Sans MS",
                "Arial Black",
            ]
        )
        self.font_size_input = QDoubleSpinBox()
        self.font_size_input.setRange(0.01, 0.20)
        self.font_size_input.setSingleStep(0.005)
        self.font_size_input.setValue(0.05)
        self.font_size_input.setDecimals(3)
        self.font_color_input = QLineEdit("#ffffff")
        self.font_bold_check = QCheckBox("Bold")
        self.font_italic_check = QCheckBox("Italic")
        self.text_align_combo = QComboBox()
        self.text_align_combo.addItems(["left", "center", "right"])
        self.text_content_input = QTextEdit()
        self.text_content_input.setFixedHeight(90)

        prop_form = QFormLayout()
        prop_form.addRow("opacity", self.opacity_input)
        prop_form.addRow("scale", self.scale_mode_combo)
        prop_form.addRow("font", self.font_family_combo)
        prop_form.addRow("font size", self.font_size_input)
        prop_form.addRow("font color", self.font_color_input)
        font_style_row = QHBoxLayout()
        font_style_row.addWidget(self.font_bold_check)
        font_style_row.addWidget(self.font_italic_check)
        prop_form.addRow("font style", font_style_row)
        prop_form.addRow("text align", self.text_align_combo)
        prop_form.addRow("text", self.text_content_input)
        right_layout.addLayout(prop_form)

        align_layout = QGridLayout()
        align_left_btn = QPushButton("Align Left")
        align_center_btn = QPushButton("Align Center")
        align_right_btn = QPushButton("Align Right")
        align_top_btn = QPushButton("Align Top")
        align_middle_btn = QPushButton("Align Middle")
        align_bottom_btn = QPushButton("Align Bottom")

        align_left_btn.clicked.connect(lambda: self._align_selected_layer("left"))
        align_center_btn.clicked.connect(lambda: self._align_selected_layer("hcenter"))
        align_right_btn.clicked.connect(lambda: self._align_selected_layer("right"))
        align_top_btn.clicked.connect(lambda: self._align_selected_layer("top"))
        align_middle_btn.clicked.connect(lambda: self._align_selected_layer("vcenter"))
        align_bottom_btn.clicked.connect(lambda: self._align_selected_layer("bottom"))

        align_layout.addWidget(align_left_btn, 0, 0)
        align_layout.addWidget(align_center_btn, 0, 1)
        align_layout.addWidget(align_right_btn, 0, 2)
        align_layout.addWidget(align_top_btn, 1, 0)
        align_layout.addWidget(align_middle_btn, 1, 1)
        align_layout.addWidget(align_bottom_btn, 1, 2)
        right_layout.addWidget(QLabel("Quick Align"))
        right_layout.addLayout(align_layout)
        right_layout.addStretch(1)

        root.addWidget(left_panel)
        root.addWidget(center_panel, 1)
        root.addWidget(right_panel)

        self._sync_canvas_config()
        self._wire_property_auto_apply()
        self._wire_video_layout_auto_apply()
        self._refresh_layer_list()
        self._refresh_preview_info()

    def _wire_property_auto_apply(self) -> None:
        self.opacity_input.textChanged.connect(lambda _v: self._on_property_edited())
        self.scale_mode_combo.currentTextChanged.connect(lambda _v: self._on_property_edited())
        self.font_family_combo.currentTextChanged.connect(lambda _v: self._on_property_edited())
        self.font_size_input.valueChanged.connect(lambda _v: self._on_property_edited())
        self.font_color_input.textChanged.connect(lambda _v: self._on_property_edited())
        self.font_bold_check.toggled.connect(lambda _v: self._on_property_edited())
        self.font_italic_check.toggled.connect(lambda _v: self._on_property_edited())
        self.text_align_combo.currentTextChanged.connect(lambda _v: self._on_property_edited())
        self.text_content_input.textChanged.connect(self._on_property_edited)

    def _on_property_edited(self) -> None:
        if self._updating_property_fields:
            return
        self._apply_properties()

    def current_state(self) -> CanvasState:
        self._sync_canvas_config()
        self.state.preset_name = self.preset_name_input.text().strip() or None
        return self.state

    def state_with_ratio_override(self, ratio: str | None) -> CanvasState:
        state = CanvasState.from_json(self.current_state().to_json())
        if ratio:
            state.config.ratio = ratio
            w, h = RATIO_TO_SIZE.get(ratio, (state.config.width_px, state.config.height_px))
            state.config.width_px = w
            state.config.height_px = h
        return state

    def _sync_canvas_config(self) -> None:
        self.state.config.ratio = self.ratio_combo.currentText().strip()
        self.state.config.bg_type = self.bg_type_combo.currentText().strip()
        self.state.config.bg_value = self.bg_value_input.text().strip() or "#000000"
        if self.state.config.ratio in RATIO_TO_SIZE:
            w, h = RATIO_TO_SIZE[self.state.config.ratio]
            self.state.config.width_px = w
            self.state.config.height_px = h
            self.width_input.setValue(w)
            self.height_input.setValue(h)
        self.state.config.fps = self.fps_input.value()

    def _on_ratio_changed(self, ratio: str) -> None:
        if ratio in RATIO_TO_SIZE:
            w, h = RATIO_TO_SIZE[ratio]
            self.width_input.setValue(w)
            self.height_input.setValue(h)
        self._sync_canvas_config()
        self._refresh_preview_info()
        self._on_video_layout_edited()

    def _on_bg_type_changed(self, _value: str) -> None:
        self._sync_canvas_config()
        self._refresh_preview_info()

    def _apply_video_layout(self) -> None:
        layer = self._primary_video_layer()
        if not layer:
            self._add_video_layer()
            layer = self._primary_video_layer()
            if not layer:
                return

        canvas_w = float(max(1, self.width_input.value()))
        canvas_h = float(max(1, self.height_input.value()))
        canvas_ratio = canvas_w / canvas_h

        ratio_name = self.video_ratio_combo.currentText().strip()
        target_ratio = VIDEO_RATIO_OPTIONS.get(ratio_name)

        if target_ratio is None:
            target_ratio = canvas_ratio

        if target_ratio >= canvas_ratio:
            max_w = 1.0
            max_h = canvas_ratio / target_ratio
        else:
            max_h = 1.0
            max_w = target_ratio / canvas_ratio

        fill_ratio = float(self.video_fill_input.value()) / 100.0
        layer_w = max(0.02, min(1.0, max_w * fill_ratio))
        layer_h = max(0.02, min(1.0, max_h * fill_ratio))

        pos = self.video_position_combo.currentText().strip().lower()
        x, y = self._position_xy(pos, layer_w, layer_h)

        layer.x = x
        layer.y = y
        layer.w = layer_w
        layer.h = layer_h
        layer.scale_mode = self.video_scale_mode_combo.currentText().strip()
        self._set_selected_layer(layer)
        self._refresh_layer_list(select_id=layer.id)

    def _wire_video_layout_auto_apply(self) -> None:
        self.video_position_combo.currentTextChanged.connect(lambda _v: self._on_video_layout_edited())
        self.video_fill_input.valueChanged.connect(lambda _v: self._on_video_layout_edited())
        self.video_scale_mode_combo.currentTextChanged.connect(lambda _v: self._on_video_layout_edited())

    def _on_video_layout_edited(self) -> None:
        if self._updating_video_layout_fields:
            return
        self._apply_video_layout()

    def _primary_video_layer(self) -> LayerItem | None:
        videos = [item for item in self.state.layers if item.layer_type == "video"]
        if not videos:
            return None
        return sorted(videos, key=lambda item: item.z_index)[0]

    @staticmethod
    def _position_xy(position: str, w: float, h: float) -> tuple[float, float]:
        if position == "top-center":
            return (1.0 - w) / 2.0, 0.0
        if position == "bottom-center":
            return (1.0 - w) / 2.0, 1.0 - h
        if position == "left-center":
            return 0.0, (1.0 - h) / 2.0
        if position == "right-center":
            return 1.0 - w, (1.0 - h) / 2.0
        if position == "top-left":
            return 0.0, 0.0
        if position == "top-right":
            return 1.0 - w, 0.0
        if position == "bottom-left":
            return 0.0, 1.0 - h
        if position == "bottom-right":
            return 1.0 - w, 1.0 - h
        return (1.0 - w) / 2.0, (1.0 - h) / 2.0

    def _add_video_layer(self) -> None:
        layer = LayerItem(
            id=uuid4().hex[:8],
            layer_type="video",
            source="__SOURCE_VIDEO__",
            x=0.0,
            y=0.0,
            w=1.0,
            h=1.0,
            z_index=len(self.state.layers) + 1,
            scale_mode="fit",
        )
        self.state.add_layer(layer)
        self._refresh_layer_list(select_id=layer.id)

    def _add_text_layer(self) -> None:
        layer = LayerItem(
            id=uuid4().hex[:8],
            layer_type="text",
            source=None,
            text_content="__TITLE__",
            x=0.05,
            y=0.85,
            w=0.9,
            h=0.08,
            z_index=len(self.state.layers) + 1,
        )
        self.state.add_layer(layer)
        self._refresh_layer_list(select_id=layer.id)

    def _add_shape_layer(self) -> None:
        layer = LayerItem(
            id=uuid4().hex[:8],
            layer_type="shape",
            source=None,
            x=0.0,
            y=0.0,
            w=1.0,
            h=0.08,
            z_index=len(self.state.layers) + 1,
            opacity=0.4,
            shape_color="#000000",
        )
        self.state.add_layer(layer)
        self._refresh_layer_list(select_id=layer.id)

    def _remove_layer(self) -> None:
        if not self._selected_layer_id:
            return
        self.state.remove_layer(self._selected_layer_id)
        self._selected_layer_id = None
        self._refresh_layer_list()

    def _move_layer(self, dz: int) -> None:
        if not self._selected_layer_id:
            return
        self.state.move_layer(self._selected_layer_id, dz)
        self._refresh_layer_list(select_id=self._selected_layer_id)

    def _refresh_layer_list(self, select_id: str | None = None) -> None:
        self.layer_list.clear()
        for layer in sorted(self.state.layers, key=lambda item: item.z_index):
            label = f"{layer.z_index:02d} | {layer.layer_type} | {layer.id}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, layer.id)
            self.layer_list.addItem(item)
            if select_id and layer.id == select_id:
                self.layer_list.setCurrentItem(item)
                self._selected_layer_id = layer.id
        self._refresh_preview_info()

    def _on_layer_selected(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None) -> None:
        if not current:
            self._selected_layer_id = None
            self.layer_type_label.setText("No layer selected")
            return

        layer_id = str(current.data(Qt.ItemDataRole.UserRole))
        layer = next((item for item in self.state.layers if item.id == layer_id), None)
        if not layer:
            return
        self._set_selected_layer(layer)
        self._refresh_preview_info()

    def _apply_properties(self) -> None:
        if not self._selected_layer_id:
            return
        layer = next((item for item in self.state.layers if item.id == self._selected_layer_id), None)
        if not layer:
            return

        layer.opacity = self._safe_float(self.opacity_input.text(), 1.0, 0.0, 1.0)
        layer.scale_mode = self.scale_mode_combo.currentText().strip()
        layer.font_family = self.font_family_combo.currentText().strip() or "Arial"
        layer.font_size_norm = float(self.font_size_input.value())
        layer.font_color = self.font_color_input.text().strip() or "#ffffff"
        layer.font_bold = self.font_bold_check.isChecked()
        layer.font_italic = self.font_italic_check.isChecked()
        layer.text_align = self.text_align_combo.currentText().strip() or "center"
        layer.text_content = self.text_content_input.toPlainText()
        self._refresh_preview_info()

    def _on_canvas_layer_selected(self, layer_id: str | None) -> None:
        self._selected_layer_id = layer_id
        if not layer_id:
            self.layer_type_label.setText("No layer selected")
            self.layer_list.clearSelection()
            self._refresh_preview_info()
            return
        layer = next((item for item in self.state.layers if item.id == layer_id), None)
        if not layer:
            return
        self._set_selected_layer(layer)
        self._select_layer_in_list(layer_id)
        self._refresh_preview_info()

    def _on_canvas_layer_moved(self, layer_id: str, next_x: float, next_y: float) -> None:
        layer = next((item for item in self.state.layers if item.id == layer_id), None)
        if not layer:
            return
        layer.x = max(-1.0, min(2.0, next_x))
        layer.y = max(-1.0, min(2.0, next_y))
        self._set_selected_layer(layer)
        self._refresh_preview_info()

    def _align_selected_layer(self, mode: str) -> None:
        if not self._selected_layer_id:
            return
        layer = next((item for item in self.state.layers if item.id == self._selected_layer_id), None)
        if not layer:
            return

        if mode == "left":
            layer.x = 0.0
        elif mode == "hcenter":
            layer.x = (1.0 - layer.w) / 2.0
        elif mode == "right":
            layer.x = 1.0 - layer.w
        elif mode == "top":
            layer.y = 0.0
        elif mode == "vcenter":
            layer.y = (1.0 - layer.h) / 2.0
        elif mode == "bottom":
            layer.y = 1.0 - layer.h

        layer.x = max(-1.0, min(2.0, layer.x))
        layer.y = max(-1.0, min(2.0, layer.y))
        self._set_selected_layer(layer)
        self._refresh_preview_info()

    def _set_selected_layer(self, layer: LayerItem) -> None:
        self._selected_layer_id = layer.id
        self.layer_type_label.setText(f"Selected: {layer.layer_type} ({layer.id})")
        self._updating_property_fields = True
        try:
            self.opacity_input.setText(f"{layer.opacity:.4f}")
            self.scale_mode_combo.setCurrentText(layer.scale_mode)
            self.font_family_combo.setCurrentText(layer.font_family or "Arial")
            self.font_size_input.setValue(float(layer.font_size_norm))
            self.font_color_input.setText(layer.font_color or "#ffffff")
            self.font_bold_check.setChecked(bool(layer.font_bold))
            self.font_italic_check.setChecked(bool(getattr(layer, "font_italic", False)))
            self.text_align_combo.setCurrentText(layer.text_align or "center")
            self.text_content_input.setPlainText(layer.text_content)
        finally:
            self._updating_property_fields = False

    def _select_layer_in_list(self, layer_id: str) -> None:
        self.layer_list.blockSignals(True)
        try:
            for index in range(self.layer_list.count()):
                item = self.layer_list.item(index)
                if str(item.data(Qt.ItemDataRole.UserRole)) == layer_id:
                    self.layer_list.setCurrentItem(item)
                    break
        finally:
            self.layer_list.blockSignals(False)

    def _refresh_preview_info(self) -> None:
        cfg = self.current_state().config
        self.preview_surface.set_preview_state(self.state, self._selected_layer_id)
        self.preview_summary.setText(
            f"{cfg.width_px} x {cfg.height_px} | ratio {cfg.ratio} | bg={cfg.bg_type} | layers={len(self.state.layers)}"
        )

    @staticmethod
    def _safe_float(raw: str, default: float, minimum: float, maximum: float) -> float:
        try:
            value = float(raw.strip() or str(default))
        except ValueError:
            value = default
        return max(minimum, min(maximum, value))
