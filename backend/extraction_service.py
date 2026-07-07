"""抽取服务：链接 → ExtractedPost。

网页旧接口和新的一键流水线共用这里，避免抓取逻辑散落在 app.py / jobs.py。
"""
import json
import logging
from typing import List, Optional

from backend import audio_transcription_service, config, gemini_video_service
from backend.models import ExtractedPost, VideoInfo
from backend.scrapers.factory import detect_platform, get_scraper

log = logging.getLogger("uvicorn.error")

_VIDEO_ANALYSIS_PLATFORMS = {"xiaohongshu", "douyin", "kuaishou", "bilibili", "wechat_video", "video"}
_NON_VIDEO_SOURCE_TYPES = {"note", "image_text", "article", "text"}
_VIDEO_SOURCE_TYPES = {"video", "short_video", "wechat_video"}


def load_sample() -> dict:
    path = config.SAMPLE_DATA_DIR / "xhs_sample.json"
    if not path.exists():
        raise FileNotFoundError("无样例数据")
    return json.loads(path.read_text(encoding="utf-8"))


def load_demo_artifact() -> dict:
    """返回一份「已经生成好」的成品，供前端案例演示一条龙重放整个流程。

    这是从真实历史记录整理出来的固定示例（自带示例配图），完全离线可用，
    不依赖图片 API，也不受用户历史增删影响。
    """
    path = config.SAMPLE_DATA_DIR / "demo_artifact.json"
    if not path.exists():
        raise FileNotFoundError("无演示成品数据")
    return json.loads(path.read_text(encoding="utf-8"))


def extract_from_url(
    url: str,
    *,
    platform_hint: Optional[str] = None,
    source_type: Optional[str] = None,
) -> ExtractedPost:
    """抓取链接内容；失败时返回 needs_manual=True 的 ExtractedPost。"""
    if not url:
        raise ValueError("请提供链接 url。")

    if "sample123" in url:
        return ExtractedPost(**load_sample())

    platform = _resolve_platform(url, platform_hint)
    if _any_video_enrichment_enabled() and gemini_video_service.looks_like_video_input(url):
        direct_video = ExtractedPost(
            platform=platform if platform != "unknown" else "video",
            source_url=url,
            video=VideoInfo(url=url),
        )
        enriched = augment_with_video_analysis(
            direct_video,
            source_url=url,
            platform=platform if platform != "unknown" else "video",
            source_type="video",
        )
        if enriched.title or enriched.body or (enriched.video and enriched.video.transcript):
            return enriched
        if (enriched.raw or {}).get("note"):
            return enriched.model_copy(update={"needs_manual": True})

    scraper = get_scraper(platform)
    if scraper is None:
        return ExtractedPost(
            platform=platform,
            source_url=url,
            needs_manual=True,
            raw={"note": f"无法识别或暂不支持的平台：{platform}。"},
        )

    try:
        extracted = scraper.fetch(url)
        return augment_with_video_analysis(
            extracted,
            source_url=url,
            platform=platform,
            source_type=source_type,
        )
    except Exception as exc:
        log.exception("scrape failed")
        return ExtractedPost(
            platform=platform,
            source_url=url,
            needs_manual=True,
            raw={"note": f"抓取异常：{exc}。"},
        )


def augment_with_video_analysis(
    extracted: ExtractedPost,
    *,
    source_url: Optional[str] = None,
    platform: Optional[str] = None,
    source_type: Optional[str] = None,
) -> ExtractedPost:
    """If a platform scraper found a real video URL, enrich it with transcript/video understanding."""
    resolved_platform = platform or extracted.platform or detect_platform(source_url or extracted.source_url or "")
    if not _should_try_video_analysis(extracted, resolved_platform, source_type):
        return extracted

    if _already_video_enriched(extracted):
        return extracted

    if not extracted.video:
        return _with_video_note(
            extracted,
            "用户选择了视频内容，但平台抓取结果里没有视频字段，无法自动提取画面/口播信息。",
            status="missing_video_payload",
        )

    video_url = extracted.video.url if extracted.video else None
    enriched = _ensure_transcript_in_body(extracted) if _has_video_transcript(extracted) else extracted

    if not video_url:
        return _with_video_note(
            enriched,
            "检测到或选择了视频内容，但平台接口没有返回可下载的视频地址，无法自动提取画面/口播信息。",
            status="missing_video_url",
        )

    if not _any_video_enrichment_enabled():
        enriched = _with_video_note(
            enriched,
            "检测到这是视频内容，但未配置可用的音频转写、Gemini 视频理解或 N8N 视频工作流，无法自动提取音频/画面信息。",
            status="disabled",
            status_key="video_transcription_status",
        )
        return _with_video_note(
            enriched,
            "检测到这是视频内容，但未配置视频理解 API，无法自动提取画面信息。",
            status="disabled",
        )

    if not _has_video_transcript(enriched) and _video_transcription_enabled():
        try:
            transcribed = audio_transcription_service.transcribe_video_url(
                video_url,
                source_url=source_url or extracted.source_url or video_url,
                platform=resolved_platform if resolved_platform != "unknown" else "video",
            )
            enriched = _merge_video_transcription(enriched, transcribed)
        except audio_transcription_service.TranscriptionPendingError as exc:
            enriched = _with_video_transcription_pending(enriched, exc, video_url)
        except Exception as exc:
            log.exception("audio transcription from scraper video url failed")
            enriched = _with_video_note(
                enriched,
                f"视频音频转写失败：{exc}。已保留平台抓取到的标题/文案。",
                status="failed",
                status_key="video_transcription_status",
            )
    elif not _has_video_transcript(enriched):
        enriched = _with_video_note(
            enriched,
            "未配置音频转写 API，未执行视频音频转文字。",
            status="disabled",
            status_key="video_transcription_status",
        )

    if _video_analysis_enabled():
        try:
            analyzed = gemini_video_service.analyze_video_url(
                video_url,
                source_url=source_url or extracted.source_url or video_url,
                platform=resolved_platform if resolved_platform != "unknown" else "video",
            )
        except Exception as exc:
            log.exception("video analysis from scraper video url failed")
            return _with_video_note(
                enriched,
                f"视频理解失败：{exc}。已保留平台抓取到的标题/文案。",
                status="failed",
            )

        return _merge_video_analysis(enriched, analyzed)

    if _video_transcription_enabled():
        return enriched

    return _with_video_note(
        enriched,
        "检测到这是视频内容，但未配置音频转写 API；已保留平台抓取到的标题/文案。",
        status="disabled",
        status_key="video_transcription_status",
    )


def _video_analysis_enabled() -> bool:
    return bool(config.GEMINI_VIDEO_AUTO_EXTRACT and (config.GEMINI_API_KEY or config.N8N_VIDEO_WEBHOOK_URL))


def _video_transcription_enabled() -> bool:
    return audio_transcription_service.is_enabled()


def _any_video_enrichment_enabled() -> bool:
    return _video_analysis_enabled() or _video_transcription_enabled()


def _should_try_video_analysis(
    extracted: ExtractedPost,
    platform: str,
    source_type: Optional[str],
) -> bool:
    source_type = _normalize_source_type(source_type)
    if source_type in _NON_VIDEO_SOURCE_TYPES:
        return False
    if platform not in _VIDEO_ANALYSIS_PLATFORMS:
        return False
    if source_type in _VIDEO_SOURCE_TYPES:
        return True
    if not extracted.video:
        return False
    return bool(
        extracted.video.url
        or extracted.video.duration
        or extracted.video.transcript
        or extracted.video.cover
    )


def _already_video_enriched(extracted: ExtractedPost) -> bool:
    raw = extracted.raw or {}
    return (
        raw.get("source") == "gemini_video"
        or raw.get("source") == "audio_transcription"
        or raw.get("video_analysis_status") == "done"
        or raw.get("video_transcription_status") == "done"
    )


def _has_video_transcript(extracted: ExtractedPost) -> bool:
    return bool(extracted.video and (extracted.video.transcript or "").strip())


def _ensure_transcript_in_body(extracted: ExtractedPost) -> ExtractedPost:
    transcript = (extracted.video.transcript if extracted.video else "").strip()
    if not transcript:
        return extracted

    body = (extracted.body or "").strip()
    if transcript in body:
        return extracted

    raw = dict(extracted.raw or {})
    raw.setdefault("video_transcription_status", "from_scraper")
    body_parts = [body] if body else []
    body_parts.append("【视频音频转写】\n" + transcript)
    return extracted.model_copy(
        update={
            "body": "\n\n".join(body_parts).strip(),
            "raw": raw,
            "needs_manual": False,
        }
    )


def _merge_video_transcription(scraped: ExtractedPost, transcribed: ExtractedPost) -> ExtractedPost:
    transcript = (transcribed.video.transcript if transcribed.video else "").strip()
    scraped_body = (scraped.body or "").strip()

    body_parts: List[str] = []
    if scraped_body:
        body_parts.append(scraped_body)
    if transcript and transcript not in scraped_body:
        body_parts.append("【视频音频转写】\n" + transcript)
    elif not scraped_body:
        body_parts.append((transcribed.body or "").strip())

    video = _merge_video(scraped.video, transcribed.video)
    raw = dict(scraped.raw or {})
    raw.update(
        {
            "video_transcription": transcribed.raw or {},
            "video_transcription_status": "done",
            "video_url": video.url if video else None,
        }
    )

    return scraped.model_copy(
        update={
            "title": (scraped.title or transcribed.title or "").strip(),
            "body": "\n\n".join(part for part in body_parts if part).strip(),
            "video": video,
            "raw": raw,
            "needs_manual": False,
            "fetched_at": transcribed.fetched_at or scraped.fetched_at,
        }
    )


def _merge_video_analysis(scraped: ExtractedPost, analyzed: ExtractedPost) -> ExtractedPost:
    scraped_body = (scraped.body or "").strip()
    analyzed_body = (analyzed.body or "").strip()
    body_parts: List[str] = []
    if scraped_body:
        body_parts.append("【平台原始文案】\n" + scraped_body)
    if analyzed_body:
        body_parts.append("【视频内容信息】\n" + analyzed_body)

    video = _merge_video(scraped.video, analyzed.video)
    raw = {
        "source": "scraper+video_analysis",
        "scraped": scraped.raw or {},
        "video_analysis": analyzed.raw or {},
        "video_analysis_status": "done",
        "video_url": video.url if video else None,
    }

    return scraped.model_copy(update={
        "title": (scraped.title or analyzed.title or "").strip(),
        "body": "\n\n".join(body_parts).strip() or analyzed_body or scraped_body,
        "tags": _merge_list(scraped.tags, analyzed.tags),
        "images": scraped.images or analyzed.images,
        "video": video,
        "raw": raw,
        "needs_manual": False,
        "fetched_at": analyzed.fetched_at or scraped.fetched_at,
    })


def _merge_video(scraped: Optional[VideoInfo], analyzed: Optional[VideoInfo]) -> Optional[VideoInfo]:
    if not scraped and not analyzed:
        return None
    base = scraped.model_dump() if scraped else {}
    extra = analyzed.model_dump() if analyzed else {}
    for key in ("url", "cover", "duration", "transcript"):
        if not base.get(key) and extra.get(key):
            base[key] = extra[key]
    if scraped and analyzed and analyzed.transcript:
        base["transcript"] = analyzed.transcript
    return VideoInfo(**base)


def _merge_list(*items: List[str]) -> List[str]:
    out: List[str] = []
    for values in items:
        for value in values or []:
            if value and value not in out:
                out.append(value)
    return out


def _with_video_note(
    extracted: ExtractedPost,
    note: str,
    *,
    status: str,
    status_key: str = "video_analysis_status",
) -> ExtractedPost:
    raw = dict(extracted.raw or {})
    existing = str(raw.get("note") or "").strip()
    raw["note"] = f"{existing}；{note}" if existing and note not in existing else note
    raw[status_key] = status
    return extracted.model_copy(update={"raw": raw})


def _with_video_transcription_pending(
    extracted: ExtractedPost,
    exc: audio_transcription_service.TranscriptionPendingError,
    video_url: str,
) -> ExtractedPost:
    enriched = _with_video_note(
        extracted,
        f"视频音频转写任务仍在处理中（TaskId={exc.task_id}），完成后会自动写入口播文字。",
        status="pending",
        status_key="video_transcription_status",
    )
    raw = dict(enriched.raw or {})
    raw.update(
        {
            "video_transcription_task_id": exc.task_id,
            "video_transcription_task_status": exc.task_status,
            "video_url": video_url,
        }
    )
    return enriched.model_copy(update={"raw": raw, "needs_manual": False})


def _resolve_platform(url: str, platform_hint: Optional[str]) -> str:
    hint = (platform_hint or "").strip()
    if hint and hint != "auto":
        return hint
    return detect_platform(url)


def _normalize_source_type(source_type: Optional[str]) -> str:
    return (source_type or "auto").strip().lower()
