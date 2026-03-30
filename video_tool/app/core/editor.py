from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Union

from app.utils.file_utils import ensure_directory


class Editor:
    def __init__(self, output_dir: Path) -> None:
        self.output_dir = ensure_directory(output_dir)

    def _ffmpeg_bin(self) -> str:
        # Priority: explicit env var -> PATH -> imageio-ffmpeg bundled binary.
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

    def trim(self, input_path: Path, start_sec: int, end_sec: int, output_name: str) -> Path:
        output_path = self.output_dir / output_name
        ffmpeg_bin = self._ffmpeg_bin()
        command = [
            ffmpeg_bin,
            "-y",
            "-i",
            str(input_path),
            "-ss",
            str(start_sec),
            "-to",
            str(end_sec),
            "-c",
            "copy",
            str(output_path),
        ]
        subprocess.run(command, check=True)
        return output_path

    def merge(self, inputs: list[Path], output_name: str) -> Path:
        output_path = self.output_dir / output_name
        list_file = self.output_dir / "merge_list.txt"
        ffmpeg_bin = self._ffmpeg_bin()

        lines = [f"file '{p.as_posix()}'" for p in inputs]
        list_file.write_text("\n".join(lines), encoding="utf-8")

        command = [
            ffmpeg_bin,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c",
            "copy",
            str(output_path),
        ]
        subprocess.run(command, check=True)
        return output_path

    def apply_template(self, input_path: Union[Path, str], template: dict, output_name: str) -> Path:
        output_path = self.output_dir / output_name
        layers = template.get("layers", [])
        input_arg = str(input_path)
        ffmpeg_bin = self._ffmpeg_bin()

        if not layers:
            command = [
                ffmpeg_bin,
                "-y",
                "-i",
                input_arg,
                "-c",
                "copy",
                str(output_path),
            ]
            subprocess.run(command, check=True)
            return output_path

        command = [ffmpeg_bin, "-y", "-i", input_arg]
        filter_parts: list[str] = []
        current_label = "[0:v]"
        image_stream_index = 1

        canvas_ratio = str(template.get("canvas_ratio", "")).strip()
        if canvas_ratio:
            ratio_float = self._ratio_to_float(canvas_ratio)
            if ratio_float > 0:
                padded_label = "[vbase]"
                filter_parts.append(
                    f"{current_label}pad="
                    f"w='if(gte(iw/ih,{ratio_float}),iw,ih*{ratio_float})':"
                    f"h='if(gte(iw/ih,{ratio_float}),iw/{ratio_float},ih)':"
                    "x='(ow-iw)/2':y='(oh-ih)/2':color=black"
                    f"{padded_label}"
                )
                current_label = padded_label

        for index, layer in enumerate(layers):
            layer_type = str(layer.get("type", "")).lower()
            position = str(layer.get("position", "top-left"))
            next_label = f"[v{index}]"

            if layer_type == "text":
                text_value = self._escape_text(str(layer.get("text", "")))
                x_expr, y_expr = self._drawtext_xy(position)
                filter_parts.append(
                    f"{current_label}drawtext=text='{text_value}':"
                    "fontcolor=white:fontsize=40:box=1:boxcolor=black@0.45:boxborderw=12:"
                    f"x={x_expr}:y={y_expr}{next_label}"
                )
                current_label = next_label
                continue

            if layer_type == "box":
                filter_parts.append(
                    f"{current_label}drawbox=x=0:y=0:w=iw:h=80:color=black@0.25:t=fill{next_label}"
                )
                current_label = next_label
                continue

            if layer_type == "image":
                image_path = str(layer.get("path", "")).strip()
                if not image_path:
                    continue
                command.extend(["-i", image_path])
                x_expr, y_expr = self._overlay_xy(position)
                scaled_label = f"[img{index}]"
                filter_parts.append(f"[{image_stream_index}:v]scale=220:-1{scaled_label}")
                filter_parts.append(
                    f"{current_label}{scaled_label}overlay=x={x_expr}:y={y_expr}{next_label}"
                )
                current_label = next_label
                image_stream_index += 1

        if not filter_parts:
            command.extend(["-c", "copy", str(output_path)])
            subprocess.run(command, check=True)
            return output_path

        command.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                current_label,
                "-map",
                "0:a?",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                str(output_path),
            ]
        )
        subprocess.run(command, check=True)
        return output_path

    @staticmethod
    def _escape_text(text: str) -> str:
        return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")

    @staticmethod
    def _drawtext_xy(position: str) -> tuple[str, str]:
        if position == "top-center":
            return "(w-text_w)/2", "20"
        if position == "top-right":
            return "w-text_w-20", "20"
        if position == "bottom-center":
            return "(w-text_w)/2", "h-text_h-20"
        if position == "bottom-left":
            return "20", "h-text_h-20"
        if position == "bottom-right":
            return "w-text_w-20", "h-text_h-20"
        if position == "center":
            return "(w-text_w)/2", "(h-text_h)/2"
        return "20", "20"

    @staticmethod
    def _overlay_xy(position: str) -> tuple[str, str]:
        if position == "top-center":
            return "(main_w-overlay_w)/2", "20"
        if position == "top-right":
            return "main_w-overlay_w-20", "20"
        if position == "bottom-center":
            return "(main_w-overlay_w)/2", "main_h-overlay_h-20"
        if position == "bottom-left":
            return "20", "main_h-overlay_h-20"
        if position == "bottom-right":
            return "main_w-overlay_w-20", "main_h-overlay_h-20"
        if position == "center":
            return "(main_w-overlay_w)/2", "(main_h-overlay_h)/2"
        return "20", "20"

    @staticmethod
    def _ratio_to_float(value: str) -> float:
        if ":" in value:
            left, right = value.split(":", maxsplit=1)
            return float(left) / float(right)
        return float(value)
