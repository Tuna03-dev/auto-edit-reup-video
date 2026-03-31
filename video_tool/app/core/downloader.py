from __future__ import annotations

import logging
import hashlib
import shutil
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

import yt_dlp

from app.models.media_item import MediaItem
from app.utils.file_utils import ensure_directory

logger = logging.getLogger(__name__)
ProgressCallback = Callable[[int, str], None]


class Downloader:
    def __init__(self, output_dir: Path, cookies_file: str | None = None) -> None:
        self.output_dir = ensure_directory(output_dir)
        self.cookies_file = cookies_file

    def download_url(
        self,
        url: str,
        quality: str,
        resolution: int | None = None,
        limit: int | None = None,
        output_dir: Path | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> None:
        def _hook(data: dict) -> None:
            if not progress_callback:
                return
            status = data.get("status", "")
            if status == "downloading":
                percent = str(data.get("_percent_str", "0")).strip().replace("%", "")
                try:
                    progress = max(0, min(100, int(float(percent))))
                except ValueError:
                    progress = 0
                progress_callback(progress, "Downloading")
            elif status == "finished":
                progress_callback(100, "Download finished")

        target_output_dir = ensure_directory(output_dir) if output_dir else self.output_dir
        ffmpeg_path = shutil.which("ffmpeg")

        effective_quality = self._build_format_selector(
            quality=quality,
            resolution=resolution,
            ffmpeg_available=ffmpeg_path is not None,
        )

        ydl_opts: dict = {
            "format": effective_quality,
            "outtmpl": str(target_output_dir / "%(uploader)s" / "%(title)s.%(ext)s"),
            "noplaylist": False,
            "progress_hooks": [_hook],
            "quiet": True,
            "ignoreerrors": True,
        }

        if self.cookies_file:
            ydl_opts["cookiefile"] = self.cookies_file

        if ffmpeg_path:
            ydl_opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)
            ydl_opts["merge_output_format"] = "mp4"
            ydl_opts["remuxvideo"] = "mp4"
        else:
            logger.warning(
                "FFmpeg not found in PATH. Falling back to single-file stream quality."
            )

        if limit and limit > 0:
            ydl_opts["playlistend"] = limit

        logger.info("Start downloading: %s", url)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

    def resolve_playback_url(self, url: str, resolution: int | None = None) -> tuple[str, str]:
        """Return a direct stream URL and display title for in-app preview playback."""
        opts = {
            "quiet": True,
            "skip_download": True,
            "noplaylist": True,
            "ignoreerrors": False,
            "format": self._build_preview_format_selector(resolution),
        }

        if self.cookies_file:
            opts["cookiefile"] = self.cookies_file

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)

        if not info:
            raise RuntimeError("Cannot resolve playback stream")

        stream_url = str(info.get("url") or "")
        if not stream_url:
            requested_formats = info.get("requested_formats") or []
            if requested_formats:
                stream_url = str(requested_formats[0].get("url") or "")

        if not stream_url:
            raise RuntimeError("No direct stream URL found")

        title = str(info.get("title") or "Selected media")
        return stream_url, title

    def download_preview_file(
        self,
        url: str,
        resolution: int | None = None,
        cache_dir: Path | None = None,
    ) -> Path:
        """Download a stable local file for preview playback.

        Direct remote playback can fail with connection resets on some sources.
        This method caches a local progressive file so QMediaPlayer can play reliably.
        """
        target_dir = ensure_directory(cache_dir or (self.output_dir / "_preview_cache"))
        cache_key = hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]

        existing = sorted(target_dir.glob(f"{cache_key}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if existing:
            return existing[0]

        ffmpeg_path = shutil.which("ffmpeg")
        opts: dict = {
            "quiet": True,
            "noplaylist": True,
            "ignoreerrors": False,
            "format": self._build_preview_format_selector(resolution),
            "outtmpl": str(target_dir / f"{cache_key}.%(ext)s"),
            "overwrites": True,
        }

        if self.cookies_file:
            opts["cookiefile"] = self.cookies_file

        if ffmpeg_path:
            opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)
            opts["merge_output_format"] = "mp4"
            opts["remuxvideo"] = "mp4"

        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.extract_info(url, download=True)

        downloaded = sorted(target_dir.glob(f"{cache_key}.*"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not downloaded:
            raise RuntimeError("Cannot create local preview file")

        return downloaded[0]

    def probe_url(self, url: str, limit: int = 20) -> list[MediaItem]:
        opts = {
            "quiet": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
            "ignoreerrors": True,
            "playlistend": limit,
        }

        if self.cookies_file:
            opts["cookiefile"] = self.cookies_file

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)

        if not info:
            return []

        entries = info.get("entries") if isinstance(info, dict) else None
        if entries:
            return [self._entry_to_media_item(entry) for entry in entries if entry]

        if isinstance(info, dict):
            return [self._entry_to_media_item(info)]

        return []

    @staticmethod
    def _entry_to_media_item(entry: dict) -> MediaItem:
        raw_url = (
            entry.get("webpage_url")
            or entry.get("url")
            or ""
        )

        if raw_url and "http" not in str(raw_url):
            raw_url = f"https://www.youtube.com/watch?v={raw_url}"

        clean_url = Downloader._canonical_single_video_url(str(raw_url))

        return MediaItem(
            title=str(entry.get("title") or "Untitled"),
            source_url=clean_url,
            uploader=str(entry.get("uploader") or entry.get("channel") or "Unknown"),
            duration_sec=entry.get("duration"),
            thumbnail_url=entry.get("thumbnail"),
        )

    @staticmethod
    def _canonical_single_video_url(url: str) -> str:
        """Remove playlist context so later resolve/render always targets one video."""
        if not url:
            return url

        parsed = urlparse(url)
        host = parsed.netloc.lower()
        if "youtube.com" in host:
            query = parse_qs(parsed.query)
            video_id = (query.get("v") or [""])[0].strip()
            if video_id:
                return f"https://www.youtube.com/watch?v={video_id}"
            return url

        if "youtu.be" in host:
            video_id = parsed.path.strip("/")
            if video_id:
                return f"https://www.youtube.com/watch?v={video_id}"
            return url

        return url

    @staticmethod
    def _build_format_selector(quality: str, resolution: int | None, ffmpeg_available: bool) -> str:
        if resolution and resolution > 0:
            if ffmpeg_available:
                return f"bestvideo[height<={resolution}]+bestaudio/best[height<={resolution}]/best"
            return f"best[height<={resolution}][ext=mp4]/best[height<={resolution}]/best[ext=mp4]/best"

        if ffmpeg_available:
            return quality

        return "best[ext=mp4]/best"

    @staticmethod
    def _build_preview_format_selector(resolution: int | None) -> str:
        # Favor direct HTTP progressive MP4 and avoid HLS/DASH to reduce demux failures.
        protocol_filter = "[protocol^=http][protocol!*=m3u8][protocol!*=dash]"
        if resolution and resolution > 0:
            return (
                f"best[height<={resolution}][ext=mp4]{protocol_filter}/"
                f"best[height<={resolution}][ext=mp4]/"
                f"best[ext=mp4]{protocol_filter}/"
                "best[ext=mp4]/best"
            )
        return f"best[ext=mp4]{protocol_filter}/best[ext=mp4]/best"
