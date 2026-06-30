"""抽取服务：链接 → ExtractedPost。

网页旧接口和新的一键流水线共用这里，避免抓取逻辑散落在 app.py / jobs.py。
"""
import json
import logging

from backend import config
from backend.models import ExtractedPost
from backend.scrapers.factory import detect_platform, get_scraper

log = logging.getLogger("uvicorn.error")


def load_sample() -> dict:
    path = config.SAMPLE_DATA_DIR / "xhs_sample.json"
    if not path.exists():
        raise FileNotFoundError("无样例数据")
    return json.loads(path.read_text(encoding="utf-8"))


def extract_from_url(url: str) -> ExtractedPost:
    """抓取链接内容；失败时返回 needs_manual=True 的 ExtractedPost。"""
    if not url:
        raise ValueError("请提供链接 url。")

    if "sample123" in url:
        return ExtractedPost(**load_sample())

    platform = detect_platform(url)
    scraper = get_scraper(platform)
    if scraper is None:
        return ExtractedPost(
            platform=platform,
            source_url=url,
            needs_manual=True,
            raw={"note": f"无法识别或暂不支持的平台：{platform}。"},
        )

    try:
        return scraper.fetch(url)
    except Exception as exc:
        log.exception("scrape failed")
        return ExtractedPost(
            platform=platform,
            source_url=url,
            needs_manual=True,
            raw={"note": f"抓取异常：{exc}。"},
        )
