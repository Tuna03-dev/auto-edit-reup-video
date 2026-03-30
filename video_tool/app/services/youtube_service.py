from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class YoutubeTarget:
    url: str
    is_channel: bool
    is_playlist: bool


def parse_target(url: str) -> YoutubeTarget:
    lowered = url.lower()
    return YoutubeTarget(
        url=url,
        is_channel=("/channel/" in lowered or "/@" in lowered),
        is_playlist=("list=" in lowered),
    )
