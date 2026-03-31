from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from app.core.layer_model import CanvasState, LayerItem, make_default_video_layer
from app.utils.file_utils import ensure_directory


class CanvasRenderer:
    def __init__(self, output_dir: Path) -> None:
        self.output_dir = ensure_directory(output_dir)

    def render(self, source_video: str, state: CanvasState, output_name: str, token_values: dict[str, str] | None = None) -> Path:
        token_values = token_values or {}
        cfg = state.config
        cw = self._ensure_even(cfg.width_px)
        ch = self._ensure_even(cfg.height_px)
        fps = max(1, int(cfg.fps))

        ffmpeg_bin = self._ffmpeg_bin()
        output_path = self.output_dir / output_name

        command: list[str] = [ffmpeg_bin, "-y", "-i", source_video]
        image_input_map: dict[str, int] = {}

        current = "[bg0]"
        filter_parts: list[str] = []

        if cfg.bg_type == "color":
            filter_parts.append(f"color=c={cfg.bg_value}:s={cw}x{ch}:r={fps}[bg0]")
        elif cfg.bg_type == "image" and cfg.bg_value:
            bg_path = self._replace_tokens(cfg.bg_value, source_video, token_values)
            command.extend(["-loop", "1", "-i", bg_path])
            filter_parts.append(f"[1:v]scale={cw}:{ch},setpts=PTS-STARTPTS[bg0]")
        else:
            blur = max(1, int(cfg.bg_blur_radius))
            filter_parts.append(f"[0:v]scale={cw}:{ch},boxblur={blur}:2[bg0]")

        layers = sorted(state.layers, key=lambda item: item.z_index)
        if not any(layer.layer_type == "video" and layer.visible for layer in layers):
            layers.append(make_default_video_layer())

        layer_counter = 0

        for layer in layers:
            if not layer.visible:
                continue

            x, y, w, h = self._norm_to_px(layer, cw, ch)
            out_label = f"[comp{layer_counter}]"

            if layer.layer_type == "video":
                source = self._replace_tokens(layer.source or "__SOURCE_VIDEO__", source_video, token_values)
                video_label = self._video_source_label(source, source_video)
                scaled = f"[lv{layer_counter}]"
                filter_parts.append(self._video_scale_expr(video_label, layer.scale_mode, w, h, scaled))
                # Keep output timeline bounded by source video when background is infinite (color/loop inputs).
                filter_parts.append(
                    f"{current}{scaled}overlay=x={x}:y={y}:shortest=1:eof_action=pass{out_label}"
                )
                current = out_label

            elif layer.layer_type == "image" and layer.source:
                image_path = self._replace_tokens(layer.source, source_video, token_values)
                if image_path not in image_input_map:
                    command.extend(["-loop", "1", "-i", image_path])
                    image_input_map[image_path] = len(image_input_map) + 1
                image_idx = image_input_map[image_path]
                scaled = f"[li{layer_counter}]"
                alpha = max(0.0, min(1.0, layer.opacity))
                filter_parts.append(
                    f"[{image_idx}:v]scale={w}:{h},format=rgba,colorchannelmixer=aa={alpha}[li{layer_counter}]"
                )
                filter_parts.append(f"{current}{scaled}overlay=x={x}:y={y}{out_label}")
                current = out_label

            elif layer.layer_type == "text":
                raw_text = self._replace_tokens(layer.text_content, source_video, token_values)
                fontsize = max(12, int(layer.font_size_norm * ch))
                wrapped_text = self._wrap_text_for_box(raw_text, box_w=w, fontsize=fontsize)
                text = self._escape_text(wrapped_text)
                alpha_hex = f"{int(max(0.0, min(1.0, layer.opacity)) * 255):02x}"
                fontcolor = f"{layer.font_color}{alpha_hex}"
                drawtext_font = self._drawtext_font_arg(layer)
                align = str(layer.text_align or "center").strip().lower()
                if align == "left":
                    x_expr = f"{x}+8"
                elif align == "right":
                    x_expr = f"{x}+{w}-text_w-8"
                else:
                    x_expr = f"{x}+({w}-text_w)/2"
                y_expr = f"{y}+({h}-text_h)/2"
                filter_parts.append(
                    f"{current}drawtext={drawtext_font}text='{text}':expansion=none:fontsize={fontsize}:"
                    f"fontcolor={fontcolor}:x={x_expr}:y={y_expr}:"
                    f"box={'1' if layer.text_bg_color else '0'}:"
                    f"boxcolor={(layer.text_bg_color or '#000000')}@{layer.text_bg_opacity}:"
                    f"boxborderw=8{out_label}"
                )
                current = out_label

            elif layer.layer_type == "shape":
                color = f"{layer.shape_color}@{max(0.0, min(1.0, layer.opacity))}"
                filter_parts.append(f"{current}drawbox=x={x}:y={y}:w={w}:h={h}:color={color}:t=fill{out_label}")
                current = out_label

            layer_counter += 1

        command.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                current,
                "-map",
                "0:a?",
                "-r",
                str(fps),
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(output_path),
            ]
        )
        subprocess.run(command, check=True)
        return output_path

    def render_from_json(self, source_video: str, state_json: str, output_name: str, token_values: dict[str, str] | None = None) -> Path:
        state = CanvasState.from_json(state_json)
        return self.render(source_video, state, output_name, token_values=token_values)

    @staticmethod
    def _norm_to_px(layer: LayerItem, canvas_w: int, canvas_h: int) -> tuple[int, int, int, int]:
        x = int(round(layer.x * canvas_w))
        y = int(round(layer.y * canvas_h))
        w = max(2, int(round(layer.w * canvas_w)))
        h = max(2, int(round(layer.h * canvas_h)))
        return x, y, CanvasRenderer._ensure_even(w), CanvasRenderer._ensure_even(h)

    @staticmethod
    def _video_source_label(layer_source: str, source_video: str) -> str:
        if layer_source == source_video:
            return "[0:v]"
        return "[0:v]"

    @staticmethod
    def _video_scale_expr(src: str, mode: str, w: int, h: int, out_label: str) -> str:
        if mode == "fill":
            return (
                f"{src}scale={w}:{h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{h}{out_label}"
            )
        if mode == "stretch":
            return f"{src}scale={w}:{h}{out_label}"
        if mode == "crop":
            return (
                f"{src}scale={w}:{h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{h}{out_label}"
            )
        return (
            f"{src}scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black{out_label}"
        )

    @staticmethod
    def _replace_tokens(value: str, source_video: str, token_values: dict[str, str]) -> str:
        source_name = token_values.get("TITLE") or CanvasRenderer._safe_source_title(source_video)
        replaced = value.replace("__SOURCE_VIDEO__", source_video)
        replaced = replaced.replace("__TITLE__", source_name)
        for key, token_value in token_values.items():
            replaced = replaced.replace(f"__CUSTOM:{key}__", token_value)
        return replaced

    @staticmethod
    def _escape_text(text: str) -> str:
        return (
            text.replace("\\", "\\\\")
            .replace("\n", "\\n")
            .replace(":", "\\:")
            .replace("'", "\\'")
            .replace("%", "\\%")
        )

    @staticmethod
    def _wrap_text_for_box(text: str, box_w: int, fontsize: int) -> str:
        """Approximate line wrapping so rendered drawtext behavior matches preview.

        FFmpeg drawtext has no robust auto-wrap for arbitrary boxes, so we wrap lines
        by a conservative character estimate based on font size and target box width.
        """
        if not text:
            return ""
        chars_per_line = max(6, int(max(1, box_w - 16) / max(1.0, fontsize * 0.55)))

        wrapped_lines: list[str] = []
        for paragraph in text.splitlines() or [text]:
            words = paragraph.split()
            if not words:
                wrapped_lines.append("")
                continue

            line = words[0]
            for word in words[1:]:
                candidate = f"{line} {word}"
                if len(candidate) <= chars_per_line:
                    line = candidate
                else:
                    wrapped_lines.append(line)
                    line = word
            wrapped_lines.append(line)
        return "\n".join(wrapped_lines)

    @staticmethod
    def _safe_source_title(source_video: str) -> str:
        if source_video.startswith(("http://", "https://")):
            parsed = urlparse(source_video)
            # Keep only URL path filename; ignore query to avoid huge tokenized text.
            name = Path(unquote(parsed.path)).stem
            return (name or "source_video").strip()
        return Path(source_video).stem.strip() or "source_video"

    @staticmethod
    def _drawtext_font_arg(layer: LayerItem) -> str:
        family = str(layer.font_family or "Arial").strip()
        style_key = "normal"
        if bool(layer.font_bold) and bool(getattr(layer, "font_italic", False)):
            style_key = "bold_italic"
        elif bool(layer.font_bold):
            style_key = "bold"
        elif bool(getattr(layer, "font_italic", False)):
            style_key = "italic"

        family_map: dict[str, dict[str, str]] = {
            "arial": {
                "normal": "arial.ttf",
                "bold": "arialbd.ttf",
                "italic": "ariali.ttf",
                "bold_italic": "arialbi.ttf",
            },
            "tahoma": {
                "normal": "tahoma.ttf",
                "bold": "tahomabd.ttf",
                "italic": "tahoma.ttf",
                "bold_italic": "tahomabd.ttf",
            },
            "times new roman": {
                "normal": "times.ttf",
                "bold": "timesbd.ttf",
                "italic": "timesi.ttf",
                "bold_italic": "timesbi.ttf",
            },
            "calibri": {
                "normal": "calibri.ttf",
                "bold": "calibrib.ttf",
                "italic": "calibrii.ttf",
                "bold_italic": "calibriz.ttf",
            },
            "verdana": {
                "normal": "verdana.ttf",
                "bold": "verdanab.ttf",
                "italic": "verdanai.ttf",
                "bold_italic": "verdanaz.ttf",
            },
        }

        windows_fonts = Path("C:/Windows/Fonts")
        style_files = family_map.get(family.lower())
        if style_files:
            font_file = windows_fonts / style_files.get(style_key, style_files.get("normal", ""))
            if font_file.exists():
                escaped = str(font_file).replace("\\", "/").replace(":", "\\:")
                return f"fontfile='{escaped}':"

        # Fallback to a known-safe font on Windows.
        fallback = windows_fonts / "arial.ttf"
        if fallback.exists():
            escaped = str(fallback).replace("\\", "/").replace(":", "\\:")
            return f"fontfile='{escaped}':"
        return ""

    @staticmethod
    def _ensure_even(value: int) -> int:
        return value if value % 2 == 0 else value + 1

    @staticmethod
    def _ffmpeg_bin() -> str:
        from_env = os.environ.get("FFMPEG_BINARY", "").strip()
        if from_env:
            return from_env

        found = shutil.which("ffmpeg")
        if found:
            return found

        try:
            import imageio_ffmpeg  # type: ignore

            bundled = imageio_ffmpeg.get_ffmpeg_exe()
            if bundled:
                return bundled
        except Exception:
            pass

        raise RuntimeError(
            "FFmpeg not found. Please install FFmpeg and add it to PATH, "
            "or set FFMPEG_BINARY to ffmpeg.exe path."
        )
