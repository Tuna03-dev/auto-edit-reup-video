from app.services.platform_detector import Platform, detect_platform


def test_detect_youtube() -> None:
    assert detect_platform("https://www.youtube.com/watch?v=abc") == Platform.YOUTUBE


def test_detect_douyin() -> None:
    assert detect_platform("https://www.douyin.com/video/123") == Platform.DOUYIN


def test_detect_unknown() -> None:
    assert detect_platform("https://example.com") == Platform.UNKNOWN
