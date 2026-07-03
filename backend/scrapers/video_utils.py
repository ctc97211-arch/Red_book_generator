"""Utilities for finding downloadable video URLs in volatile scraper payloads."""
from typing import Any


_IMAGE_KEY_PARTS = (
    "avatar",
    "cover",
    "icon",
    "image",
    "img",
    "logo",
    "pic",
    "poster",
    "thumb",
)
_VIDEO_CONTEXT_KEY_PARTS = (
    "backup",
    "dash",
    "download",
    "h264",
    "h265",
    "master",
    "media",
    "mp4",
    "play",
    "stream",
    "url_list",
    "urllist",
    "video",
)
_VIDEO_URL_MARKERS = (
    ".m3u8",
    ".m4v",
    ".mov",
    ".mp4",
    ".webm",
    "douyinvod",
    "mpvideo",
    "sns-video",
    "videoplayback",
    "voddash",
    "wxvideo",
)
_IMAGE_URL_MARKERS = (
    ".avif",
    ".gif",
    ".jpeg",
    ".jpg",
    ".png",
    ".webp",
    "avatar",
    "image",
    "pic",
)


def find_video_url(*values: Any) -> str:
    """Return the first likely downloadable video URL from nested API payloads."""
    for value in values:
        found = _find_video_url(value, video_context=False)
        if found:
            return found
    return ""


def looks_like_video_url(value: str) -> bool:
    text = str(value or "").strip()
    if not _is_http_url(text) or _looks_like_image_url(text):
        return False
    lower = text.lower()
    return any(marker in lower for marker in _VIDEO_URL_MARKERS)


def _find_video_url(value: Any, *, video_context: bool) -> str:
    if isinstance(value, str):
        candidate = value.strip()
        if not _is_http_url(candidate):
            return ""
        if video_context and not _looks_like_image_url(candidate):
            return candidate
        return candidate if looks_like_video_url(candidate) else ""

    if isinstance(value, list):
        for item in value:
            found = _find_video_url(item, video_context=video_context)
            if found:
                return found
        return ""

    if not isinstance(value, dict):
        return ""

    children = []
    for key, item in value.items():
        key_l = str(key).lower()
        if _is_image_key(key_l):
            continue
        child_context = video_context or _is_video_context_key(key_l)

        if isinstance(item, str):
            candidate = item.strip()
            if _is_http_url(candidate):
                if child_context and not _looks_like_image_url(candidate):
                    return candidate
                if looks_like_video_url(candidate):
                    return candidate

        children.append((child_context, item))

    # Prefer walking video-ish branches first so an author/profile URL does not
    # win over play_addr/url_list/master_url fields.
    children.sort(key=lambda pair: not pair[0])
    for child_context, item in children:
        found = _find_video_url(item, video_context=child_context)
        if found:
            return found
    return ""


def _is_http_url(value: str) -> bool:
    return value.startswith(("http://", "https://"))


def _is_image_key(key: str) -> bool:
    return any(part in key for part in _IMAGE_KEY_PARTS)


def _is_video_context_key(key: str) -> bool:
    return any(part in key for part in _VIDEO_CONTEXT_KEY_PARTS)


def _looks_like_image_url(value: str) -> bool:
    lower = value.lower().split("?", 1)[0].split("#", 1)[0]
    return any(marker in lower for marker in _IMAGE_URL_MARKERS)
