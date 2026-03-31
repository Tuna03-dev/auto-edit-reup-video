from __future__ import annotations

from pathlib import Path

from app.core.canvas_renderer import CanvasRenderer


class BatchLayerService:
    def __init__(self, renderer: CanvasRenderer) -> None:
        self.renderer = renderer

    def render_video_with_preset_json(
        self,
        source_video: str,
        preset_json: str,
        output_name: str,
        index: int,
        token_values: dict[str, str] | None = None,
    ) -> Path:
        merged_tokens = {
            "INDEX": str(index),
        }
        if token_values:
            merged_tokens.update(token_values)
        return self.renderer.render_from_json(
            source_video=source_video,
            state_json=preset_json,
            output_name=output_name,
            token_values=merged_tokens,
        )
