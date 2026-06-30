"""按链接域名识别平台、获取对应抓取器。"""
from typing import Optional

from backend import config
from backend.scrapers.base import Scraper

_TIKHUB_PLATFORMS = {"xiaohongshu", "douyin", "kuaishou"}


def detect_platform(url: str) -> str:
    u = (url or "").lower()
    if "xiaohongshu.com" in u or "xhslink.com" in u:
        return "xiaohongshu"
    if "douyin.com" in u or "iesdouyin" in u:
        return "douyin"
    if "kuaishou.com" in u or "kwai" in u:
        return "kuaishou"
    return "unknown"


def get_scraper(platform: str) -> Optional[Scraper]:
    # 配了 TikHub Key → 三平台统一改走 TikHub 稳定抓取（本地 best-effort 作为代码兜底保留）。
    if config.TIKHUB_API_KEY and platform in _TIKHUB_PLATFORMS:
        from backend.scrapers.tikhub import TikHubScraper
        return TikHubScraper(platform)
    if platform == "xiaohongshu":
        from backend.scrapers.xiaohongshu import XiaohongshuScraper
        return XiaohongshuScraper()
    if platform == "douyin":
        from backend.scrapers.douyin import DouyinScraper
        return DouyinScraper()
    if platform == "kuaishou":
        from backend.scrapers.kuaishou import KuaishouScraper
        return KuaishouScraper()
    return None
