from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Optional
from uuid import uuid4


@dataclass(slots=True)
class CanvasConfig:
    ratio: str
    width_px: int
    height_px: int
    fps: int = 30
    bg_type: str = "color"
    bg_value: str = "#000000"
    bg_blur_radius: int = 30


@dataclass(slots=True)
class LayerItem:
    id: str
    layer_type: str
    source: Optional[str]
    x: float = 0.0
    y: float = 0.0
    w: float = 1.0
    h: float = 1.0
    rotation: float = 0.0
    opacity: float = 1.0
    scale_mode: str = "fit"
    z_index: int = 0
    visible: bool = True
    locked: bool = False
    text_content: str = ""
    font_family: str = "Arial"
    font_size_norm: float = 0.05
    font_color: str = "#ffffff"
    font_bold: bool = False
    font_italic: bool = False
    text_align: str = "center"
    text_bg_color: Optional[str] = None
    text_bg_opacity: float = 0.6
    shape_type: str = "rect"
    shape_color: str = "#ffffff"
    shape_border_color: Optional[str] = None
    shape_border_width: float = 0.002
    shape_corner_radius: float = 0.0
    trim_start: Optional[float] = None
    trim_end: Optional[float] = None
    mute_audio: bool = False


@dataclass(slots=True)
class CanvasState:
    config: CanvasConfig
    layers: list[LayerItem] = field(default_factory=list)
    version: str = "1.0"
    preset_name: Optional[str] = None

    def to_json(self) -> str:
        payload = {
            "version": self.version,
            "preset_name": self.preset_name,
            "config": asdict(self.config),
            "layers": [asdict(layer) for layer in self.layers],
        }
        return json.dumps(payload, indent=2)

    @classmethod
    def from_json(cls, text: str) -> "CanvasState":
        raw = json.loads(text)
        config = CanvasConfig(**raw["config"])
        layers = [LayerItem(**layer) for layer in raw.get("layers", [])]
        return cls(
            config=config,
            layers=layers,
            version=str(raw.get("version", "1.0")),
            preset_name=raw.get("preset_name"),
        )

    def add_layer(self, layer: LayerItem) -> None:
        self.layers.append(layer)
        self.layers.sort(key=lambda item: item.z_index)

    def remove_layer(self, layer_id: str) -> None:
        self.layers = [layer for layer in self.layers if layer.id != layer_id]

    def move_layer(self, layer_id: str, dz: int) -> None:
        target = next((item for item in self.layers if item.id == layer_id), None)
        if not target:
            return
        target.z_index += dz
        self.layers.sort(key=lambda item: item.z_index)


class UndoManager:
    def __init__(self, max_states: int = 50) -> None:
        self.max_states = max_states
        self._undo_stack: list[str] = []
        self._redo_stack: list[str] = []

    def push(self, state: CanvasState) -> None:
        self._undo_stack.append(state.to_json())
        if len(self._undo_stack) > self.max_states:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self, current_state: CanvasState) -> Optional[CanvasState]:
        if not self._undo_stack:
            return None
        self._redo_stack.append(current_state.to_json())
        return CanvasState.from_json(self._undo_stack.pop())

    def redo(self, current_state: CanvasState) -> Optional[CanvasState]:
        if not self._redo_stack:
            return None
        self._undo_stack.append(current_state.to_json())
        return CanvasState.from_json(self._redo_stack.pop())

    def clear(self) -> None:
        self._undo_stack.clear()
        self._redo_stack.clear()


def make_default_video_layer() -> LayerItem:
    return LayerItem(
        id=uuid4().hex[:8],
        layer_type="video",
        source="__SOURCE_VIDEO__",
        x=0.0,
        y=0.0,
        w=1.0,
        h=1.0,
        z_index=1,
        scale_mode="fit",
    )
