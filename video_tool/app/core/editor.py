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
        # Temporary ratio-only mode: skip overlay layers to validate output geometry first.
        layers: list[dict] = []
        input_arg = str(input_path)
        ffmpeg_bin = self._ffmpeg_bin()

        canvas_ratio = str(template.get("canvas_ratio", "")).strip()
        if not canvas_ratio:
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
        current_label = "[vnorm]"

        # x264 requires even dimensions; normalize first so all later filters are safe.
        filter_parts.append("[0:v]scale=w='trunc(iw/2)*2':h='trunc(ih/2)*2'[vnorm]")

        ratio_float = self._ratio_to_float(canvas_ratio)
        if ratio_float <= 0:
            raise ValueError("Invalid canvas ratio")

        padded_label = "[vbase]"
        padded_sar_label = "[vbasesar]"
        canvas_w = f"trunc(if(gte(iw/ih,{ratio_float}),iw,ih*{ratio_float})/2)*2"
        canvas_h = f"trunc(if(gte(iw/ih,{ratio_float}),iw/{ratio_float},ih)/2)*2"
        # Match preview behavior: fit full source into target canvas ratio, no crop, no stretch.
        filter_parts.append(
            f"{current_label}pad=w='{canvas_w}':h='{canvas_h}':"
            "x='(ow-iw)/2':y='(oh-ih)/2':color=black"
            f"{padded_label}"
        )
        filter_parts.append(f"{padded_label}setsar=1{padded_sar_label}")
        padded_label = padded_sar_label
        current_label = padded_label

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

    @staticmethod
    def _drawtext_font_arg() -> str:
        windows_font = Path("C:/Windows/Fonts/arial.ttf")
        if windows_font.exists():
            # FFmpeg drawtext requires escaping ':' in Windows paths.
            escaped = str(windows_font).replace("\\", "/").replace(":", "\\:")
            return f"fontfile='{escaped}':"
        return ""
