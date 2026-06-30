"""抓取器抽象接口与公共工具。"""
from abc import ABC, abstractmethod
from datetime import datetime, timezone

from backend.models import ExtractedPost


class Scraper(ABC):
    platform: str = "unknown"

    @abstractmethod
    def fetch(self, url: str) -> ExtractedPost:
        """抓取链接内容并归一化为 ExtractedPost。

        约定：失败 / 被反爬拦截时**不要抛异常**，而是返回 needs_manual_post(...)，
        让前端引导用户手动粘贴，保证整条流水线不中断。
        """
        raise NotImplementedError


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def needs_manual_post(url: str, platform: str, note: str = "") -> ExtractedPost:
    """构造一个「需手动粘贴」的占位结果。"""
    return ExtractedPost(
        platform=platform,
        source_url=url,
        needs_manual=True,
        fetched_at=now_iso(),
        raw={"note": note},
    )
