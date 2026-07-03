"""按链接域名识别平台、获取对应抓取器。"""
from typing import Optional

from backend.scrapers.base import Scraper

_TIKHUB_PLATFORMS = {"xiaohongshu", "douyin", "kuaishou", "bilibili"}
_JIZHILE_PLATFORMS = {"wechat_article", "wechat_video"}


def detect_platform(url: str) -> str:
    u = (url or "").lower()
    if "xiaohongshu.com" in u or "xhslink.com" in u:
        return "xiaohongshu"
    if "douyin.com" in u or "iesdouyin" in u:
        return "douyin"
    if "bilibili.com" in u or "b23.tv" in u:
        return "bilibili"
    if "mp.weixin.qq.com" in u or "__biz=" in u:
        return "wechat_article"
    if "channels.weixin.qq.com" in u or "finder.video.qq.com" in u:
        return "wechat_video"
    if "kuaishou.com" in u or "kwai" in u:
        return "kuaishou"
    return "unknown"


def get_scraper(platform: str) -> Optional[Scraper]:
    # 公众号 / 视频号按需求固定走极致了适配层。
    if platform in _JIZHILE_PLATFORMS:
        from backend.scrapers.jizhile import JizhileScraper
        return JizhileScraper(platform)

    # 抖音 / B 站等平台优先走 TikHub；小红书 / 快手保留本地兜底。
    if platform in {"douyin", "bilibili"}:
        from backend.scrapers.tikhub import TikHubScraper
        return TikHubScraper(platform)
    if platform in {"xiaohongshu", "kuaishou"}:
        from backend import config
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
