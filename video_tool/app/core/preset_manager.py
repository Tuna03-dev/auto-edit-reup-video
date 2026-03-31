from __future__ import annotations

from pathlib import Path

from app.core.layer_model import CanvasState
from app.utils.file_utils import ensure_directory


class PresetValidationError(ValueError):
    pass


class PresetManager:
    def __init__(self, preset_dir: Path) -> None:
        self.preset_dir = ensure_directory(preset_dir)

    def list_presets(self) -> list[str]:
        return sorted(path.stem for path in self.preset_dir.glob("*.json"))

    def save_state(self, name: str, state: CanvasState) -> Path:
        clean_name = name.strip()
        if not clean_name:
            raise PresetValidationError("Preset name is required")
        self.validate_state(state)
        output = self.preset_dir / f"{clean_name}.json"
        output.write_text(state.to_json(), encoding="utf-8")
        return output

    def load_state(self, name: str) -> CanvasState:
        path = self.preset_dir / f"{name.strip()}.json"
        if not path.exists():
            raise FileNotFoundError(f"Preset not found: {name}")
        return self.load_state_from_path(path)

    def load_state_from_path(self, path: Path) -> CanvasState:
        state = CanvasState.from_json(path.read_text(encoding="utf-8"))
        self.validate_state(state)
        return state

    @staticmethod
    def validate_state(state: CanvasState) -> None:
        cfg = state.config
        if cfg.width_px <= 0 or cfg.height_px <= 0:
            raise PresetValidationError("Canvas width/height must be positive")
        if cfg.fps <= 0:
            raise PresetValidationError("FPS must be positive")
        if cfg.bg_type not in {"color", "image", "video_blur"}:
            raise PresetValidationError("bg_type must be one of: color, image, video_blur")

        for layer in state.layers:
            if layer.layer_type not in {"video", "image", "text", "shape"}:
                raise PresetValidationError(f"Unsupported layer_type: {layer.layer_type}")
            if not 0.0 <= layer.opacity <= 1.0:
                raise PresetValidationError(f"Layer opacity out of range: {layer.id}")
            if layer.scale_mode not in {"fit", "fill", "stretch", "crop"}:
                raise PresetValidationError(f"Unsupported scale_mode: {layer.scale_mode}")
