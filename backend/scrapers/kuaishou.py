"""快手抓取占位（Phase B 实现）。接口已就位，当前直接回退到手动粘贴。"""
from backend.models import ExtractedPost
from backend.scrapers.base import Scraper, needs_manual_post


class KuaishouScraper(Scraper):
    platform = "kuaishou"

    def fetch(self, url: str) -> ExtractedPost:
        return needs_manual_post(
            url, self.platform,
            "快手抓取尚未实现（Phase B）。请手动粘贴视频文案/口播，或后续接入解析 API / Playwright。",
        )
