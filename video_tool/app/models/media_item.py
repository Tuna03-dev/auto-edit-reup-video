from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class MediaItem:
    title: str
    source_url: str
    uploader: str = "Unknown"
    duration_sec: int | float | str | None = None
    thumbnail_url: str | None = None

    @property
    def duration_label(self) -> str:
        if not self.duration_sec:
            return "--:--"

        try:
            total_seconds = max(0, int(float(self.duration_sec)))
        except (TypeError, ValueError):
            return "--:--"

        minutes, seconds = divmod(total_seconds, 60)
        hours, minutes = divmod(minutes, 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"
