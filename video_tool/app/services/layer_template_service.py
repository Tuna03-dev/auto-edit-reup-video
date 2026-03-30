from __future__ import annotations

import json
from pathlib import Path


class LayerTemplateService:
    def __init__(self, templates_path: Path) -> None:
        self.templates_path = templates_path
        self._ensure_templates_file()

    def list_template_names(self) -> list[str]:
        templates = self._load_all()
        return sorted(templates.keys())

    def get_template(self, name: str) -> dict | None:
        templates = self._load_all()
        return templates.get(name)

    def save_simple_template(
        self,
        name: str,
        layer_type: str,
        position: str,
        text_value: str = "",
        image_path: str = "",
    ) -> None:
        safe_name = name.strip()
        if not safe_name:
            raise ValueError("Template name is required")

        layer: dict[str, str] = {
            "type": layer_type,
            "position": position,
        }

        if layer_type == "text":
            if not text_value.strip():
                raise ValueError("Text value is required for text layer")
            layer["text"] = text_value.strip()

        if layer_type == "image":
            if not image_path.strip():
                raise ValueError("Image path is required for image layer")
            layer["path"] = image_path.strip()

        templates = self._load_all()
        templates[safe_name] = {
            "name": safe_name,
            "layers": [layer],
        }
        self._save_all(templates)

    def save_center_video_text_template(
        self,
        name: str,
        canvas_ratio: str,
        top_text: str,
        bottom_text: str,
    ) -> None:
        safe_name = name.strip()
        if not safe_name:
            raise ValueError("Template name is required")

        ratio = canvas_ratio.strip() or "19:6"
        if ":" not in ratio:
            raise ValueError("Canvas ratio must be in format W:H, for example 19:6")

        top = top_text.strip() or "xin chao"
        bottom = bottom_text.strip() or "cam on"

        templates = self._load_all()
        templates[safe_name] = {
            "name": safe_name,
            "canvas_ratio": ratio,
            "layers": [
                {
                    "type": "text",
                    "text": top,
                    "position": "top-center",
                },
                {
                    "type": "text",
                    "text": bottom,
                    "position": "bottom-center",
                },
            ],
        }
        self._save_all(templates)

    def _ensure_templates_file(self) -> None:
        if self.templates_path.exists():
            return

        self.templates_path.parent.mkdir(parents=True, exist_ok=True)
        self._save_all(self._default_templates())

    def _load_all(self) -> dict[str, dict]:
        raw = self.templates_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {}
        return data

    def _save_all(self, templates: dict[str, dict]) -> None:
        self.templates_path.write_text(
            json.dumps(templates, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _default_templates() -> dict[str, dict]:
        return {
            "watermark_top_right": {
                "name": "watermark_top_right",
                "layers": [
                    {
                        "type": "text",
                        "text": "@your_channel",
                        "position": "top-right",
                    }
                ],
            },
            "caption_bottom": {
                "name": "caption_bottom",
                "layers": [
                    {
                        "type": "text",
                        "text": "Your headline here",
                        "position": "bottom-left",
                    }
                ],
            },
            "cinematic_box": {
                "name": "cinematic_box",
                "layers": [
                    {
                        "type": "box",
                        "position": "top-left",
                    }
                ],
            },
        }
