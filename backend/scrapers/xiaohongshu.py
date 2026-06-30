"""小红书 best-effort 抓取骨架。

思路：GET 笔记页 → 取出内嵌的 window.__INITIAL_STATE__ → 解析 note 字段。
现实：小红书反爬很强，无登录 Cookie 时大概率拿不到内容；此时**优雅回退**到 needs_manual。
真实稳定抓取见 README 的 Phase B（Playwright + 登录态，参考 MediaCrawler）。

可在 .env 配置 XHS_COOKIE（你自己的登录 Cookie）以提升成功率。
"""
import json
from typing import Any, Dict, Optional

from backend import config
from backend.models import Author, ExtractedPost, Metrics
from backend.scrapers.base import Scraper, needs_manual_post, now_iso

_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _to_int(v: Any) -> Optional[int]:
    try:
        return int(str(v).replace(",", "").strip())
    except (ValueError, TypeError):
        return None  # 形如 "1.2万" 的无法直接转，保留 None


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
        return ExtractedPost(
            platform=self.platform,
            source_url=url,
            title=note.get("title") or "",
            body=note.get("desc") or "",
            tags=tags,
            author=Author(name=user.get("nickname"), id=user.get("userId")),
            images=[u for u in images if u],
            metrics=Metrics(
                likes=_to_int(interact.get("likedCount")),
                collects=_to_int(interact.get("collectedCount")),
                comments=_to_int(interact.get("commentCount")),
                shares=_to_int(interact.get("shareCount")),
            ),
            raw={"interactInfo": interact},
            fetched_at=now_iso(),
            needs_manual=False,
        )
