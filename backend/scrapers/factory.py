"""按链接域名识别平台、获取对应抓取器。"""
from typing import Optional

from backend.scrapers.base import Scraper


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
