"""小红书 best-effort 抓取骨架。

思路：GET 笔记页 → 取出内嵌的 window.__INITIAL_STATE__ → 解析 note 字段。
现实：小红书反爬很强，无登录 Cookie 时大概率拿不到内容；此时**优雅回退**到 needs_manual。
真实稳定抓取见 README 的 Phase B（Playwright + 登录态，参考 MediaCrawler）。

可在 .env 配置 XHS_COOKIE（你自己的登录 Cookie）以提升成功率。
"""
import json
from typing import Any, Dict, Optional

from backend import config
from backend.models import Author, ExtractedPost, Metrics, VideoInfo
from backend.scrapers.base import Scraper, needs_manual_post, now_iso
from backend.scrapers.video_utils import find_video_url

_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _to_int(v: Any) -> Optional[int]:
    try:
        return int(str(v).replace(",", "").strip())
    except (ValueError, TypeError):
        return None  # 形如 "1.2万" 的无法直接转，保留 None


def _to_float(v: Any) -> Optional[float]:
    if v is None:
        return None
    try:
        return float(str(v).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


class XiaohongshuScraper(Scraper):
    platform = "xiaohongshu"

    def fetch(self, url: str) -> ExtractedPost:
        try:
            html = self._get_html(url)
        except Exception as exc:  # 网络层失败 → 回退
            return needs_manual_post(url, self.platform, f"请求失败：{exc}")

        state = self._extract_initial_state(html)
        if not state:
            return needs_manual_post(
                url, self.platform,
                "未取到 __INITIAL_STATE__（多半被反爬拦截或需登录 Cookie）。可在 .env 配 XHS_COOKIE 重试。",
            )

        note = self._pick_note(state)
        if not note:
            return needs_manual_post(url, self.platform, "页面里没有解析到笔记内容。")

        return self._to_post(url, note)

    # ---------- 内部 ----------

    def _get_html(self, url: str) -> str:
        import httpx  # 延迟导入

        headers = {"User-Agent": _UA, "Referer": "https://www.xiaohongshu.com/"}
        if config.XHS_COOKIE:
            headers["Cookie"] = config.XHS_COOKIE
        with httpx.Client(follow_redirects=True, timeout=15, headers=headers) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.text

    @staticmethod
    def _extract_initial_state(html: str) -> Optional[Dict[str, Any]]:
        marker = "window.__INITIAL_STATE__="
        i = html.find(marker)
        if i == -1:
            return None
        start = i + len(marker)
        depth = 0
        raw = None
        for j in range(start, len(html)):
            c = html[j]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    raw = html[start : j + 1]
                    break
        if raw is None:
            return None
        raw = raw.replace("undefined", "null")  # 小红书会塞 undefined，非法 JSON
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None

    @staticmethod
    def _pick_note(state: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            note_map = (state.get("note") or {}).get("noteDetailMap") or {}
            for entry in note_map.values():
                note = entry.get("note") if isinstance(entry, dict) else None
                if note:
                    return note
        except (AttributeError, TypeError):
            return None
        return None

    def _to_post(self, url: str, note: Dict[str, Any]) -> ExtractedPost:
        interact = note.get("interactInfo") or {}
        images = [
            (im.get("urlDefault") or im.get("url") or "")
            for im in (note.get("imageList") or [])
        ]
        tags = [t.get("name", "") for t in (note.get("tagList") or []) if t.get("name")]
        user = note.get("user") or {}
        video = _video_info(note, images[0] if images else None)
        return ExtractedPost(
            platform=self.platform,
            source_url=url,
            title=note.get("title") or "",
            body=note.get("desc") or "",
            tags=tags,
            author=Author(name=user.get("nickname"), id=user.get("userId")),
            images=[u for u in images if u],
            video=video,
            metrics=Metrics(
                likes=_to_int(interact.get("likedCount")),
                collects=_to_int(interact.get("collectedCount")),
                comments=_to_int(interact.get("commentCount")),
                shares=_to_int(interact.get("shareCount")),
            ),
            raw={"interactInfo": interact, "video": note.get("video") or note.get("videoInfo")},
            fetched_at=now_iso(),
            needs_manual=False,
        )


def _video_info(note: Dict[str, Any], cover: Optional[str]) -> Optional[VideoInfo]:
    video = note.get("video") or note.get("videoInfo") or note.get("video_info") or {}
    note_type = str(
        note.get("type")
        or note.get("noteType")
        or note.get("note_type")
        or note.get("mediaType")
        or ""
    ).lower()
    has_video_payload = isinstance(video, dict) and bool(video)
    is_video_note = "video" in note_type or note_type in {"2", "normal_video"}
    if not (has_video_payload or is_video_note):
        return None

    video_url = find_video_url(video, note.get("videoList"), note.get("media"), note)
    duration = _to_float(
        _dig(video, "duration")
        or _dig(video, "capa", "duration")
        or note.get("duration")
        or note.get("videoDuration")
    )
    if duration and duration > 1000:
        duration = duration / 1000.0
    transcript = (
        video.get("transcript")
        or video.get("subtitle")
        or note.get("transcript")
        or note.get("subtitle")
    ) if isinstance(video, dict) else None

    if not (video_url or cover or duration or transcript):
        return None
    return VideoInfo(
        url=video_url or None,
        cover=cover,
        duration=duration,
        transcript=str(transcript).strip() if transcript else None,
    )


def _dig(d: Any, *keys: str) -> Any:
    cur = d
    for key in keys:
        if isinstance(cur, dict):
            cur = cur.get(key)
        else:
            return None
    return cur
