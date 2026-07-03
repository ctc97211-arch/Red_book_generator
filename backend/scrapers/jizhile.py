"""极致了 / 大家啦抓取适配器：公众号、视频号 → ExtractedPost。

这里尽量不把具体套餐的端点写死，而是通过 .env 配置：
- JIZHILE_OFFICIAL_ACCOUNT_ENDPOINT：公众号文章/账号接口
- JIZHILE_VIDEO_ACCOUNT_ENDPOINT：视频号接口，默认使用 D3 可下载链接接口

原因：极致了接口的权限、附加码和返回字段会随账号套餐变化。适配器只负责：
1. 按平台选择端点；
2. 按接口要求把链接、object_id 和 key 发给接口；
3. 宽松解析常见字段；
4. 失败时返回 needs_manual=True，而不是中断整条流水线。
"""
import re
from typing import Any, Dict, List, Optional

from backend import config
from backend.models import Author, ExtractedPost, Metrics, VideoInfo
from backend.scrapers.base import Scraper, needs_manual_post, now_iso


class JizhileError(Exception):
    """极致了调用层错误。"""


class JizhileScraper(Scraper):
    def __init__(self, platform: str):
        self.platform = platform

    def fetch(self, raw_url: str) -> ExtractedPost:
        endpoint = self._endpoint()
        if not config.JIZHILE_API_KEY:
            return needs_manual_post(raw_url, self.platform, "未配置 JIZHILE_API_KEY，无法调用极致了接口。")
        if not endpoint:
            return needs_manual_post(
                raw_url,
                self.platform,
                "未配置极致了接口端点：公众号填 JIZHILE_OFFICIAL_ACCOUNT_ENDPOINT，视频号填 JIZHILE_VIDEO_ACCOUNT_ENDPOINT。",
            )

        try:
            data = self._call(endpoint, raw_url)
            return self._parse(raw_url, data)
        except JizhileError as exc:
            return needs_manual_post(raw_url, self.platform, f"极致了抓取失败：{exc}")
        except Exception as exc:
            return needs_manual_post(raw_url, self.platform, f"极致了结果解析异常：{exc}")

    def _endpoint(self) -> str:
        if self.platform == "wechat_article":
            return config.JIZHILE_OFFICIAL_ACCOUNT_ENDPOINT
        if self.platform == "wechat_video":
            return config.JIZHILE_VIDEO_ACCOUNT_ENDPOINT
        return ""

    def _call(self, endpoint: str, url: str) -> Dict[str, Any]:
        import httpx

        api_url = endpoint if endpoint.startswith(("http://", "https://")) else (
            config.JIZHILE_BASE_URL.rstrip("/") + "/" + endpoint.lstrip("/")
        )
        payload = self._payload(url)
        if config.JIZHILE_API_KEY_FIELD:
            payload[config.JIZHILE_API_KEY_FIELD] = config.JIZHILE_API_KEY
        if config.JIZHILE_VERIFYCODE:
            payload["verifycode"] = config.JIZHILE_VERIFYCODE

        headers = {"User-Agent": "post-clone/1.0"}
        if config.JIZHILE_API_KEY_HEADER:
            headers[config.JIZHILE_API_KEY_HEADER] = config.JIZHILE_API_KEY

        method = config.JIZHILE_HTTP_METHOD
        try:
            with httpx.Client(timeout=config.JIZHILE_TIMEOUT, headers=headers) as client:
                if method == "GET":
                    resp = client.get(api_url, params=payload)
                elif config.JIZHILE_PAYLOAD_STYLE == "json":
                    resp = client.post(api_url, json=payload)
                else:
                    resp = client.post(api_url, data=payload)
        except Exception as exc:
            raise JizhileError(f"网络错误：{exc}") from exc

        if resp.status_code == 401 or resp.status_code == 403:
            raise JizhileError(f"鉴权失败（{resp.status_code}），请检查 key / 附加码 / 套餐权限")
        if resp.status_code >= 400:
            raise JizhileError(f"HTTP {resp.status_code}：{resp.text[:200]}")

        try:
            payload = resp.json()
        except Exception as exc:
            raise JizhileError(f"返回非 JSON：{exc}") from exc

        code = payload.get("code") or payload.get("status") or payload.get("errcode")
        if code not in (None, 0, 1, 200, "0", "1", "200", "success"):
            msg = payload.get("message") or payload.get("msg") or payload.get("errmsg") or payload
            raise JizhileError(f"业务码 {code}：{str(msg)[:200]}")
        return payload

    def _payload(self, raw_text: str) -> Dict[str, Any]:
        if self.platform == "wechat_video":
            object_id, object_nonce_id = _extract_video_object_ids(raw_text)
            if not object_id:
                raise JizhileError(
                    "视频号 D3 接口需要 object_id；普通分享链接里如果没有 object_id，"
                    "需要先通过其他接口换取视频唯一 id，或手动粘贴 object_id。"
                )
            payload = {"object_id": object_id, "type": "3"}
            if object_nonce_id:
                payload["object_nonce_id"] = object_nonce_id
            return payload

        return {
            "url": raw_text,
            "link": raw_text,
            "share_url": raw_text,
            "platform": self.platform,
        }

    def _parse(self, url: str, payload: Dict[str, Any]) -> ExtractedPost:
        item = _first_item(payload)
        title = _first_text(item, ("title", "post_title", "article_title", "desc", "description", "name"))
        body = _first_text(
            item,
            ("content", "article_content", "text", "desc", "description", "digest", "summary", "abstract"),
        )
        tags = _tags(item)
        images = _images(item)
        author = Author(
            name=_first_text(item, ("author", "nickname", "nick_name", "account_name", "name")) or None,
            id=_first_text(item, ("biz", "__biz", "author_id", "account_id", "fakeid", "id")) or None,
        )
        metrics = Metrics(
            likes=_count(_first_value(item, ("likes", "like_count", "like_num", "read_like_count"))),
            collects=_count(_first_value(item, ("collects", "collect_count", "fav_count"))),
            comments=_count(_first_value(item, ("comments", "comment_count", "comment_num"))),
            shares=_count(_first_value(item, ("shares", "share_count", "share_num"))),
        )
        video = _video(item, images[0] if images else None) if self.platform == "wechat_video" else None

        if not (title.strip() or body.strip()):
            note = (
                "极致了已返回视频下载信息，但未解析到标题/正文。"
                "如果已配置 Gemini 视频理解，后端会继续尝试用视频 URL 抽取内容；"
                "否则请把原文/口播粘贴到左下角手动编辑。"
            ) if video and video.url else (
                "极致了已返回数据，但未解析到标题/正文。请检查端点返回字段，或把原文粘贴到左下角手动编辑。"
            )
            return ExtractedPost(
                platform=self.platform,
                source_url=url,
                title="",
                body="",
                tags=tags,
                author=author,
                images=images,
                video=video,
                metrics=metrics,
                raw={"source": "jizhile", "data": payload, "note": note},
                fetched_at=now_iso(),
                needs_manual=True,
            )

        return ExtractedPost(
            platform=self.platform,
            source_url=url,
            title=title.strip(),
            body=body.strip(),
            tags=tags,
            author=author,
            images=images,
            video=video,
            metrics=metrics,
            raw={"source": "jizhile", "data": payload},
            fetched_at=now_iso(),
            needs_manual=False,
        )


def _first_item(payload: Dict[str, Any]) -> Dict[str, Any]:
    cur: Any = payload
    for key in ("data", "result", "info"):
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
            break
    if isinstance(cur, dict):
        for key in ("list", "items", "rows", "records", "articles", "videos"):
            value = cur.get(key)
            if isinstance(value, list) and value:
                return value[0] if isinstance(value[0], dict) else {"value": value[0]}
        return cur
    if isinstance(cur, list) and cur:
        return cur[0] if isinstance(cur[0], dict) else {"value": cur[0]}
    return payload


def _first_value(d: Dict[str, Any], keys) -> Any:
    for key in keys:
        if isinstance(d, dict) and d.get(key) not in (None, ""):
            return d[key]
    return None


def _first_text(d: Dict[str, Any], keys) -> str:
    value = _first_value(d, keys)
    return "" if value is None else str(value)


def _extract_video_object_ids(text: str) -> tuple[str, str]:
    clean = str(text or "").strip()
    object_id = _first_regex(
        clean,
        (
            r"(?:object_id|objectId|objectid|feed_id|feedId|id)\s*[=:]\s*([0-9]{12,})",
            r"(?:object_id|objectId|objectid|feed_id|feedId|id)%3D([0-9]{12,})",
        ),
    )
    if not object_id and re.fullmatch(r"[0-9]{12,}", clean):
        object_id = clean
    if not object_id:
        object_id = _first_regex(clean, (r"\b([0-9]{16,})\b",))

    object_nonce_id = _first_regex(
        clean,
        (
            r"(?:object_nonce_id|objectNonceId|objectnonceid|nonce_id|nonceId)\s*[=:]\s*([0-9A-Za-z_-]+)",
            r"(?:object_nonce_id|objectNonceId|objectnonceid|nonce_id|nonceId)%3D([0-9A-Za-z_-]+)",
        ),
    )
    return object_id or "", object_nonce_id or ""


def _first_regex(text: str, patterns) -> str:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1)
    return ""


def _tags(d: Dict[str, Any]) -> List[str]:
    raw = _first_value(d, ("tags", "tag", "keywords", "keyword", "category"))
    if raw is None:
        return []
    if isinstance(raw, str):
        parts = raw.replace("，", ",").replace("#", ",").split(",")
    elif isinstance(raw, list):
        parts = raw
    else:
        parts = [raw]
    out: List[str] = []
    for part in parts:
        if isinstance(part, dict):
            text = part.get("name") or part.get("title") or part.get("tag")
        else:
            text = part
        text = str(text or "").strip().lstrip("#")
        if text and text not in out:
            out.append(text)
    return out[:12]


def _images(d: Dict[str, Any]) -> List[str]:
    candidates = [
        _first_value(d, ("cover", "cover_url", "image", "img", "pic", "thumb", "thumb_url")),
        _first_value(d, ("images", "image_list", "pics", "pic_list")),
    ]
    out: List[str] = []
    for candidate in candidates:
        for url in _url_list(candidate):
            if url and url not in out:
                out.append(url)
    return out


def _url_list(value: Any) -> List[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return _url_list(
            value.get("url")
            or value.get("src")
            or value.get("cover")
            or value.get("url_list")
            or value.get("urls")
        )
    if isinstance(value, list):
        out: List[str] = []
        for item in value:
            out.extend(_url_list(item))
        return out
    return []


def _video_download_url(d: Dict[str, Any]) -> str:
    direct = _first_value(
        d,
        (
            "video_url",
            "videoUrl",
            "download_url",
            "downloadUrl",
            "download",
            "video_download_url",
            "videoDownloadUrl",
            "play_url",
            "playUrl",
            "mp4",
            "url",
        ),
    )
    first = _first_video_url(direct)
    if first:
        return first
    return _find_video_url(d)


def _first_video_url(value: Any) -> str:
    for url in _url_list(value):
        if _looks_like_video_url(url):
            return url
    return ""


def _find_video_url(value: Any) -> str:
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str) and _looks_like_video_url(item):
                key_l = str(key).lower()
                if "video" in key_l or "download" in key_l or "url" in key_l or "mp4" in key_l:
                    return item
            found = _find_video_url(item)
            if found:
                return found
    if isinstance(value, list):
        for item in value:
            found = _find_video_url(item)
            if found:
                return found
    return ""


def _looks_like_video_url(value: str) -> bool:
    text = str(value or "").strip()
    if not text.startswith(("http://", "https://")):
        return False
    lower = text.lower()
    return any(marker in lower for marker in (".mp4", ".m3u8", "video", "mpvideo", "finder", "wxvideo"))


def _count(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).strip().replace(",", "")
    try:
        if text.endswith("万"):
            return int(float(text[:-1]) * 10_000)
        if text.endswith("亿"):
            return int(float(text[:-1]) * 100_000_000)
        return int(float(text))
    except ValueError:
        return None


def _video(d: Dict[str, Any], cover: Optional[str]) -> Optional[VideoInfo]:
    duration = _count(_first_value(d, ("duration", "duration_ms", "play_duration")))
    if duration and duration > 1000:
        duration = int(duration / 1000)
    transcript = _first_text(d, ("transcript", "subtitle", "caption", "desc", "description"))
    video_url = _video_download_url(d)
    if not (cover or duration or transcript or video_url):
        return None
    return VideoInfo(url=video_url or None, cover=cover, duration=duration, transcript=transcript or None)
