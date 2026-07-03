"""TikHub 抓取：用 TikHub 聚合 API 稳定抓取 小红书 / 抖音 / 快手 帖子。

文档：https://docs.tikhub.io   Base：https://api.tikhub.io
鉴权：HTTP Header  Authorization: Bearer <TIKHUB_API_KEY>

按链接取数的端点（本模块用到的）：
  小红书  GET /api/v1/xiaohongshu/web/get_note_id_and_xsec_token?share_text=<纯链接>
          GET /api/v1/xiaohongshu/web/get_note_info_v7?note_id=&xsec_token=
  抖音    GET /api/v1/douyin/web/fetch_one_video_by_share_url?share_url=<链接>
  快手    GET /api/v1/kuaishou/web/fetch_one_video_by_url?url=<链接>
  B 站    GET /api/v1/bilibili/web/fetch_one_video?bv_id=<BV号>

注意：小红书的换 id 端点只接受**纯链接**，分享文案里夹带中文会 400，故先用正则抠出 URL。

设计原则：
- 三平台共用一个 TikHubScraper，platform 决定调用哪条链路；
- 解析「宽容」：每个字段做多重兜底，并把完整 data 存进 raw，便于排查 / 二次解析；
- 任何失败都**不抛异常**，统一回退 needs_manual_post(...)，保证整条流水线不中断。
"""
from typing import Any, Dict, List, Optional

from backend import config
from backend.models import Author, ExtractedPost, Metrics, VideoInfo
from backend.scrapers.base import Scraper, needs_manual_post, now_iso
from backend.scrapers.video_utils import find_video_url


class TikHubError(Exception):
    """TikHub 调用层错误（网络 / 鉴权 / 业务码非 200）。"""


class TikHubScraper(Scraper):
    """单实例服务三平台，由 platform 决定具体链路。"""

    def __init__(self, platform: str):
        self.platform = platform

    def fetch(self, raw_url: str) -> ExtractedPost:
        url = _extract_url(raw_url) or raw_url  # 分享文案 → 纯链接
        try:
            if self.platform == "xiaohongshu":
                data = self._fetch_xiaohongshu(url)
                return self._parse_xiaohongshu(raw_url, data)
            if self.platform == "douyin":
                data = self._get("/api/v1/douyin/web/fetch_one_video_by_share_url",
                                 {"share_url": url})
                return self._parse_douyin(raw_url, data)
            if self.platform == "bilibili":
                bv_id = _bilibili_bv_id(url)
                if bv_id:
                    data = self._get(config.TIKHUB_BILIBILI_ENDPOINT, {"bv_id": bv_id})
                else:
                    data = self._get(config.TIKHUB_BILIBILI_URL_ENDPOINT, {"url": url})
                return self._parse_bilibili(raw_url, data)
            if self.platform == "kuaishou":
                data = self._get("/api/v1/kuaishou/web/fetch_one_video_by_url",
                                 {"url": url})
                return self._parse_kuaishou(raw_url, data)
            return needs_manual_post(url, self.platform, f"TikHub 暂不支持的平台：{self.platform}")
        except TikHubError as exc:
            return needs_manual_post(url, self.platform, f"TikHub 抓取失败：{exc}")
        except Exception as exc:  # 解析等意外 → 也优雅兜底
            return needs_manual_post(url, self.platform, f"TikHub 结果解析异常：{exc}")

    # ---------- HTTP ----------

    def _get(self, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """调用 TikHub 端点，返回业务 data（已剥壳）。失败抛 TikHubError。"""
        if not config.TIKHUB_API_KEY:
            raise TikHubError("未配置 TIKHUB_API_KEY")

        import httpx  # 延迟导入，未启用 TikHub 时不增加依赖压力

        headers = {
            "Authorization": f"Bearer {config.TIKHUB_API_KEY}",
            "User-Agent": "post-clone/1.0",
        }
        base = config.TIKHUB_BASE_URL.rstrip("/")
        last_exc: Optional[Exception] = None
        resp = None
        for attempt in range(3):  # 网络/SSL 偶发抖动 → 最多重试 3 次
            try:
                with httpx.Client(timeout=config.TIKHUB_TIMEOUT, headers=headers) as client:
                    resp = client.get(base + path, params=params)
                break
            except Exception as exc:
                last_exc = exc
        if resp is None:
            raise TikHubError(f"网络错误（重试 3 次仍失败）：{last_exc}")

        if resp.status_code == 401 or resp.status_code == 403:
            raise TikHubError(f"鉴权失败（{resp.status_code}），请检查 API Key / 套餐额度")
        if resp.status_code >= 400:
            raise TikHubError(f"HTTP {resp.status_code}：{resp.text[:200]}")

        try:
            payload = resp.json()
        except Exception as exc:
            raise TikHubError(f"返回非 JSON：{exc}") from exc

        # TikHub 统一外壳：{"code":200, "data":{...}}（部分端点用 router/message 等）
        code = payload.get("code")
        if code is not None and int(code) != 200:
            msg = payload.get("message") or payload.get("detail") or payload
            raise TikHubError(f"业务码 {code}：{str(msg)[:200]}")

        data = payload.get("data")
        if data is None:
            raise TikHubError("返回缺少 data 字段")
        return data

    def _fetch_xiaohongshu(self, url: str) -> Dict[str, Any]:
        """小红书两步：先由纯链接换 note_id+xsec_token，再取笔记详情(v7)。"""
        ids = self._get("/api/v1/xiaohongshu/web/get_note_id_and_xsec_token",
                        {"share_text": url})
        note_id = _dig(ids, "note_id") or _dig(ids, "noteId") or _dig(ids, "id")
        xsec_token = _dig(ids, "xsec_token") or _dig(ids, "xsecToken")
        if not note_id or not xsec_token:
            raise TikHubError(f"未取到 note_id/xsec_token（返回：{str(ids)[:200]}）")
        return self._get("/api/v1/xiaohongshu/web/get_note_info_v7",
                         {"note_id": note_id, "xsec_token": xsec_token})

    # ---------- 解析：各平台 data → ExtractedPost ----------

    def _parse_xiaohongshu(self, url: str, data: Dict[str, Any]) -> ExtractedPost:
        note = _first_note(data)
        title = _s(_dig(note, "title"))
        body = _s(_dig(note, "desc")) or _s(_dig(note, "description"))
        tags = _xhs_tags(note)
        images = _xhs_images(note)
        author = _author(_dig(note, "user") or _dig(note, "author") or {},
                         name_keys=("nickname", "name", "nick_name"),
                         id_keys=("userid", "user_id", "userId", "id"))
        metrics = _metrics(_dig(note, "interact_info") or _dig(note, "interactInfo") or note,
                           like=("liked_count", "likedCount", "like_count", "likes"),
                           collect=("collected_count", "collectedCount", "collect_count"),
                           comment=("comments_count", "comment_count", "commentCount", "comments"),
                           share=("shared_count", "share_count", "shareCount"))
        video = _xhs_video(note)
        return self._post(url, title=title, body=body, tags=tags, images=images,
                          author=author, metrics=metrics, video=video, raw=data)

    def _parse_douyin(self, url: str, data: Dict[str, Any]) -> ExtractedPost:
        aweme = _dig(data, "aweme_detail") or _dig(data, "aweme") or data
        if isinstance(_dig(aweme, "aweme_list"), list) and aweme["aweme_list"]:
            aweme = aweme["aweme_list"][0]
        desc = _s(_dig(aweme, "desc"))
        title, body = _split_caption(desc)
        tags = _hashtags_from_text_extra(aweme)
        images = _douyin_images(aweme)
        author = _author(_dig(aweme, "author") or {},
                         name_keys=("nickname", "name"),
                         id_keys=("sec_uid", "uid", "id"))
        metrics = _metrics(_dig(aweme, "statistics") or {},
                           like=("digg_count", "like_count"),
                           collect=("collect_count",),
                           comment=("comment_count",),
                           share=("share_count",))
        video = _douyin_video(aweme)
        return self._post(url, title=title, body=body, tags=tags, images=images,
                          author=author, metrics=metrics, video=video, raw=data)

    def _parse_kuaishou(self, url: str, data: Dict[str, Any]) -> ExtractedPost:
        photo = _dig(data, "photo") or _dig(data, "feeds") or data
        if isinstance(photo, list) and photo:
            photo = photo[0]
        caption = _s(_dig(photo, "caption")) or _s(_dig(photo, "desc"))
        title, body = _split_caption(caption)
        tags = _ks_tags(photo, caption)
        cover = _first_url(_dig(photo, "coverUrls")) or _s(_dig(photo, "cover"))
        images = [cover] if cover else []
        author = _author(_dig(photo, "user") or photo,
                         name_keys=("userName", "user_name", "nickName", "name"),
                         id_keys=("userId", "user_id", "id"))
        metrics = _metrics(photo,
                           like=("likeCount", "like_count", "liked_count"),
                           collect=("collectCount", "collect_count"),
                           comment=("commentCount", "comment_count"),
                           share=("shareCount", "share_count", "forwardCount"))
        dur = _to_num(_dig(photo, "duration"))
        video_url = find_video_url(photo)
        video = VideoInfo(
            url=video_url or None,
            cover=cover or None,
            duration=(dur / 1000.0 if dur and dur > 1000 else dur),
        ) if cover or dur or video_url else None
        return self._post(url, title=title, body=body, tags=tags, images=images,
                          author=author, metrics=metrics, video=video, raw=data)

    def _parse_bilibili(self, url: str, data: Dict[str, Any]) -> ExtractedPost:
        item = _dig(data, "data") or _dig(data, "view") or _dig(data, "video") or data
        title = _s(_dig(item, "title"))
        body = _s(_dig(item, "desc")) or _s(_dig(item, "description"))
        tags = _bilibili_tags(item)
        cover = _s(_dig(item, "pic")) or _first_url(_dig(item, "cover"))
        images = [cover] if cover else []
        owner = _dig(item, "owner") or _dig(item, "author") or {}
        author = _author(owner, name_keys=("name", "nickname"), id_keys=("mid", "uid", "id"))
        stat = _dig(item, "stat") or _dig(item, "statistics") or {}
        metrics = _metrics(stat,
                           like=("like", "likes", "like_count"),
                           collect=("favorite", "collect", "collect_count"),
                           comment=("reply", "comment", "comment_count"),
                           share=("share", "share_count"))
        duration = _to_num(_dig(item, "duration"))
        video_url = find_video_url(item, data)
        video = VideoInfo(
            url=video_url or None,
            cover=cover or None,
            duration=duration,
        ) if cover or duration or video_url else None
        return self._post(url, title=title, body=body, tags=tags, images=images,
                          author=author, metrics=metrics, video=video, raw=data)

    # ---------- 组装 ----------

    def _post(self, url: str, *, title: str, body: str, tags: List[str],
              images: List[str], author: Author, metrics: Metrics,
              video: Optional[VideoInfo], raw: Dict[str, Any]) -> ExtractedPost:
        # 至少要有正文或标题，否则视为抓取没拿到有效内容 → 引导手动
        if not (title.strip() or body.strip()):
            return needs_manual_post(
                url, self.platform,
                "TikHub 已返回但未解析到标题/正文，请手动粘贴（完整返回见 raw）。",
            )
        return ExtractedPost(
            platform=self.platform,
            source_url=url,
            title=title.strip(),
            body=body.strip(),
            tags=tags,
            author=author,
            images=[i for i in images if i],
            video=video,
            metrics=metrics,
            fetched_at=now_iso(),
            needs_manual=False,
            raw={"source": "tikhub", "data": raw},
        )


# ============ 解析工具（模块级，纯函数，便于单测）============

def _extract_url(text: str) -> str:
    """从分享文案里抠出第一个 http(s) 链接（小红书换 id 端点只认纯链接）。"""
    import re
    m = re.search(r"https?://[^\s，。、）)】\"']+", text or "")
    return m.group(0) if m else ""


def _bilibili_bv_id(text: str) -> str:
    """从 B 站 URL / 分享文案里提取 BV 号。"""
    import re
    m = re.search(r"\b(BV[0-9A-Za-z]+)\b", text or "")
    return m.group(1) if m else ""


def _dig(d: Any, *keys: str) -> Any:
    """安全取 dict 链：_dig(d,'a','b') == d['a']['b']，缺失返回 None。"""
    cur = d
    for k in keys:
        if isinstance(cur, dict):
            cur = cur.get(k)
        else:
            return None
    return cur


def _s(v: Any) -> str:
    return "" if v is None else str(v)


def _to_num(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _to_count(v: Any) -> Optional[int]:
    """数字计数：支持 int / "1234" / "1.2万" / "3亿"。无法解析返回 None。"""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v).strip().replace(",", "")
    if not s:
        return None
    try:
        if s.endswith("万"):
            return int(float(s[:-1]) * 10_000)
        if s.endswith("亿"):
            return int(float(s[:-1]) * 100_000_000)
        return int(float(s))
    except ValueError:
        return None


def _first_url(v: Any) -> str:
    """从「url 列表 / {url_list:[...]} / [{url:..}]」里取第一个 url。"""
    if not v:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        return _first_url(v.get("url_list") or v.get("urlList") or v.get("url"))
    if isinstance(v, list) and v:
        first = v[0]
        if isinstance(first, str):
            return first
        if isinstance(first, dict):
            return _s(first.get("url") or first.get("url_default") or _first_url(first.get("url_list")))
    return ""


def _author(d: Dict[str, Any], *, name_keys, id_keys) -> Author:
    return Author(name=_first_present(d, name_keys) or None,
                  id=_first_present(d, id_keys) or None)


def _first_present(d: Any, keys) -> str:
    if not isinstance(d, dict):
        return ""
    for k in keys:
        if d.get(k):
            return _s(d[k])
    return ""


def _metrics(d: Dict[str, Any], *, like, collect, comment, share) -> Metrics:
    def pick(keys):
        for k in keys:
            if isinstance(d, dict) and d.get(k) is not None:
                c = _to_count(d[k])
                if c is not None:
                    return c
        return None
    return Metrics(likes=pick(like), collects=pick(collect),
                   comments=pick(comment), shares=pick(share))


def _split_caption(caption: str) -> tuple:
    """视频/口播没有独立标题：首行当标题，整段当正文（标题<=30 字时才拆）。"""
    caption = (caption or "").strip()
    if not caption:
        return "", ""
    first = caption.splitlines()[0].strip()
    title = first if 0 < len(first) <= 30 else ""
    return title, caption


def _first_note(data: Dict[str, Any]) -> Dict[str, Any]:
    """小红书详情壳层多变。get_note_info_v7 实测为 data.data[0].note_list[0]；
    其余形态（note / note_card / items[0].note_card）一并兜底。"""
    # v7：内层还套一层 {code,success,data:[{note_list:[...]}],...}
    inner = _dig(data, "data")
    if isinstance(inner, list) and inner:
        nl = _dig(inner[0], "note_list")
        if isinstance(nl, list) and nl and isinstance(nl[0], dict):
            return nl[0]
    for path in (("note",), ("note_card",), ("noteCard",), ("data", "note"),
                 ("data", "note_card")):
        v = _dig(data, *path)
        if isinstance(v, dict) and v:
            return v
    items = _dig(data, "items") or _dig(data, "note_list")
    if isinstance(items, list) and items:
        it = items[0]
        return _dig(it, "note_card") or _dig(it, "note") or it
    return data if isinstance(data, dict) else {}


def _xhs_tags(note: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    # v7 用 hash_tag[].name（干净话题名）；老结构用 tag_list / topics 兜底
    for tag in (_dig(note, "hash_tag") or _dig(note, "tag_list") or
                _dig(note, "topics") or _dig(note, "tags") or []):
        if isinstance(tag, dict):
            name = tag.get("name") or tag.get("tag_name")
            if name:
                out.append(str(name).lstrip("#"))
        elif isinstance(tag, str):
            out.append(tag.lstrip("#"))
    # 去重保序
    seen, uniq = set(), []
    for t in out:
        if t and t not in seen:
            seen.add(t); uniq.append(t)
    return uniq


def _xhs_images(note: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for img in (_dig(note, "images_list") or _dig(note, "image_list") or
                _dig(note, "images") or _dig(note, "imageList") or []):
        u = _first_url(img) if not isinstance(img, str) else img
        if u:
            out.append(u)
    return out


def _xhs_video(note: Dict[str, Any]) -> Optional[VideoInfo]:
    video = _dig(note, "video") or _dig(note, "video_info") or _dig(note, "videoInfo") or {}
    note_type = _s(
        _dig(note, "type")
        or _dig(note, "note_type")
        or _dig(note, "noteType")
        or _dig(note, "media_type")
        or _dig(note, "mediaType")
    ).lower()
    has_video_payload = isinstance(video, dict) and bool(video)
    is_video_note = "video" in note_type or note_type in {"2", "normal_video"}
    if not (has_video_payload or is_video_note):
        return None
    cover = (_first_url(_dig(note, "image_list")) or
             _first_url(_dig(video, "image")) or
             _first_url(_dig(video, "cover")))
    dur = _to_num(_dig(video, "duration") or _dig(video, "capa", "duration"))
    if dur and dur > 1000:  # 毫秒 → 秒
        dur = dur / 1000.0
    video_url = find_video_url(video, _dig(note, "video_list"), _dig(note, "media"), note)
    transcript = _s(
        _dig(video, "transcript")
        or _dig(video, "subtitle")
        or _dig(note, "transcript")
        or _dig(note, "subtitle")
    )
    if not (cover or dur or video_url or transcript):
        return None
    return VideoInfo(
        url=video_url or None,
        cover=cover or None,
        duration=dur,
        transcript=transcript or None,
    )


def _hashtags_from_text_extra(aweme: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for te in (_dig(aweme, "text_extra") or []):
        name = te.get("hashtag_name") if isinstance(te, dict) else None
        if name:
            out.append(str(name).lstrip("#"))
    return out


def _douyin_images(aweme: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for img in (_dig(aweme, "images") or []):
        u = _first_url(img)
        if u:
            out.append(u)
    return out


def _douyin_video(aweme: Dict[str, Any]) -> Optional[VideoInfo]:
    video = _dig(aweme, "video")
    if not video:
        return None
    cover = _first_url(_dig(video, "cover")) or _first_url(_dig(video, "origin_cover"))
    dur = _to_num(_dig(video, "duration") or _dig(aweme, "duration"))
    if dur and dur > 1000:
        dur = dur / 1000.0
    video_url = find_video_url(video)
    transcript = _s(_dig(aweme, "video_text") or _dig(aweme, "caption") or _dig(video, "subtitle"))
    if not (cover or dur or video_url or transcript):
        return None
    return VideoInfo(
        url=video_url or None,
        cover=cover or None,
        duration=dur,
        transcript=transcript or None,
    )


def _ks_tags(photo: Dict[str, Any], caption: str) -> List[str]:
    out: List[str] = []
    for tag in (_dig(photo, "tags") or _dig(photo, "tagItems") or []):
        if isinstance(tag, dict):
            name = tag.get("name") or tag.get("tagName")
            if name:
                out.append(str(name).lstrip("#"))
        elif isinstance(tag, str):
            out.append(tag.lstrip("#"))
    if not out and caption:  # 兜底：从正文里抠 #话题
        import re
        out = [m.lstrip("#") for m in re.findall(r"#([^#\s]+)", caption)]
    return out


def _bilibili_tags(item: Dict[str, Any]) -> List[str]:
    raw = _dig(item, "tag") or _dig(item, "tags") or []
    if isinstance(raw, str):
        parts = [x.strip() for x in raw.replace("，", ",").split(",")]
    elif isinstance(raw, list):
        parts = []
        for tag in raw:
            if isinstance(tag, dict):
                parts.append(_s(tag.get("tag_name") or tag.get("name") or tag.get("title")))
            else:
                parts.append(_s(tag))
    else:
        parts = []
    out: List[str] = []
    for part in parts:
        part = part.strip().lstrip("#")
        if part and part not in out:
            out.append(part)
    return out
