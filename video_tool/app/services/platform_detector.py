from __future__ import annotations

from enum import Enum


class Platform(str, Enum):
    YOUTUBE = "youtube"
    DOUYIN = "douyin"
    UNKNOWN = "unknown"


def detect_platform(url: str) -> Platform:
    lowered = url.lower()
    if "youtube.com" in lowered or "youtu.be" in lowered:
        return Platform.YOUTUBE
    if "douyin.com" in lowered:
        return Platform.DOUYIN
    return Platform.UNKNOWN
