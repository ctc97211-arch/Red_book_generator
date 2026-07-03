"""Gemini 视频理解：视频 URL → ExtractedPost。

实现参考用户提供的 n8n 工作流：
POST /v1beta/models/{model}:generateContent
contents[0].parts = inline_data(video base64) + text(prompt)

后端会把可下载的视频 URL 临时读成 bytes/base64，再交给 Gemini 输出分镜逆向 Markdown。
"""
import base64
import logging
import mimetypes
import re
import time
from typing import Any, Dict, List, Optional

import httpx

log = logging.getLogger("uvicorn.error")

from backend import config
from backend.llm.base import loads_lenient
from backend.models import Author, ExtractedPost, Metrics, VideoInfo
from backend.scrapers.base import now_iso
from backend.scrapers.factory import detect_platform


_VIDEO_EXT_RE = re.compile(r"\.(mp4|mov|m4v|webm|mpeg|mpg|avi)(?:[?#].*)?$", re.I)
_YOUTUBE_RE = re.compile(r"(youtube\.com|youtu\.be)", re.I)


def looks_like_video_input(url: str) -> bool:
    clean = (url or "").strip()
    return bool(clean and (_YOUTUBE_RE.search(clean) or _VIDEO_EXT_RE.search(clean)))


def analyze_video_url(
    video_url: str,
    *,
    source_url: Optional[str] = None,
    platform: Optional[str] = None,
    mime_type: Optional[str] = None,
) -> ExtractedPost:
    """调用 Gemini 分析视频 URL，并返回可直接进入现有生成链路的 ExtractedPost。"""
    url = (video_url or "").strip()
    if not url:
        raise ValueError("缺少 video_url。")

    if config.N8N_VIDEO_WEBHOOK_URL:
        return _call_n8n_video_workflow(
            url,
            source_url=source_url or url,
            platform=platform or detect_platform(source_url or url) or "video",
            mime_type=mime_type,
        )

    if not config.GEMINI_API_KEY:
        raise RuntimeError("缺少 GEMINI_API_KEY，无法调用 Gemini 视频理解。")

    result = _call_gemini_video(url, mime_type=mime_type)
    return _to_extracted_post(
        result,
        source_url=source_url or url,
        platform=platform or detect_platform(source_url or url) or "video",
    )


def _call_n8n_video_workflow(
    video_url: str,
    *,
    source_url: str,
    platform: str,
    mime_type: Optional[str] = None,
) -> ExtractedPost:
    payload = {
        "workflow": "video_analyze",
        "workflow_version": "2026-07-02-pipeline-v3",
        "video_url": video_url,
        "source_url": source_url,
        "platform": platform,
        "mime_type": mime_type,
    }
    try:
        resp = httpx.post(config.N8N_VIDEO_WEBHOOK_URL, json=payload, timeout=config.N8N_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        raise RuntimeError(f"n8n 视频理解工作流失败：{exc}") from exc

    extracted = data.get("extracted") if isinstance(data, dict) else data
    if not isinstance(extracted, dict):
        raise RuntimeError("n8n 视频理解工作流未返回 ExtractedPost JSON。")
    return ExtractedPost(**extracted)


def _call_gemini_video(video_url: str, *, mime_type: Optional[str] = None) -> Dict[str, Any]:
    endpoint = (
        config.GEMINI_API_BASE_URL.rstrip("/")
        + f"/v1beta/models/{config.GEMINI_VIDEO_MODEL}:generateContent"
    )
    resolved_mime_type = mime_type or _guess_mime_type(video_url)
    video_part = _video_part(video_url, resolved_mime_type)

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    video_part,
                    {"text": _analysis_prompt()},
                ],
            }
        ],
    }
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        config.GEMINI_API_KEY_HEADER: config.GEMINI_API_KEY,
    }

    resp = _post_gemini_with_retry(endpoint, payload, headers)

    data = resp.json()
    text = _extract_response_text(data)
    if not text:
        raise RuntimeError("Gemini 未返回可解析的视频分析文本。")

    try:
        parsed = loads_lenient(text)
    except Exception:
        parsed = {"analysis_markdown": text}
    return parsed if isinstance(parsed, dict) else {"summary": str(parsed)}


def _post_gemini_with_retry(
    endpoint: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
) -> httpx.Response:
    """POST 到 Gemini，遇到瞬时网络错误（连接被断开/超时）时自动重试若干次。

    走代理访问 Google 时，上传较大的视频常出现「Server disconnected」这类瞬时错误，
    同一个视频这次失败、下次又成功。这里做有限重试，把这种抖动兜住；
    但对 HTTP 4xx/5xx 这类真实的接口错误不重试，直接抛出真实原因。
    """
    attempts = max(1, config.GEMINI_VIDEO_MAX_RETRIES + 1)
    last_exc: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            resp = httpx.post(endpoint, json=payload, headers=headers, timeout=config.GEMINI_VIDEO_TIMEOUT)
            resp.raise_for_status()
            return resp
        except httpx.HTTPStatusError as exc:
            # 接口明确返回了状态码（鉴权失败、模型不存在等）——真实错误，不重试。
            raise RuntimeError(_gemini_http_error(exc.response)) from exc
        except httpx.TransportError as exc:
            # 连接层瞬时错误（断连/超时/代理抖动）——值得重试。
            last_exc = exc
            if attempt < attempts:
                log.warning(
                    "Gemini 视频理解请求瞬时失败（第 %s/%s 次）：%s，%.1fs 后重试",
                    attempt,
                    attempts,
                    exc,
                    1.5 * attempt,
                )
                time.sleep(1.5 * attempt)
                continue
            raise RuntimeError(
                f"Gemini 视频理解请求失败（重试 {attempts} 次仍失败）：{exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Gemini 视频理解请求失败：{exc}") from exc

    # 理论上不会走到这里；兜底以防万一。
    raise RuntimeError(f"Gemini 视频理解请求失败：{last_exc}")


def _video_part(video_url: str, mime_type: str) -> Dict[str, Any]:
    if _YOUTUBE_RE.search(video_url):
        return {"file_data": {"mime_type": mime_type, "file_uri": video_url}}
    video_bytes = _download_video(video_url)
    return {
        "inline_data": {
            "mime_type": mime_type,
            "data": base64.b64encode(video_bytes).decode("ascii"),
        }
    }


def _download_video(video_url: str) -> bytes:
    max_bytes = int(config.GEMINI_VIDEO_MAX_MB * 1024 * 1024)
    try:
        with httpx.stream("GET", video_url, follow_redirects=True, timeout=config.GEMINI_VIDEO_TIMEOUT) as resp:
            resp.raise_for_status()
            content_length = resp.headers.get("content-length")
            if content_length and int(content_length) > max_bytes:
                raise RuntimeError(f"视频文件超过 {config.GEMINI_VIDEO_MAX_MB:g}MB，请改用更小文件或后续 Files API。")
            chunks = []
            total = 0
            for chunk in resp.iter_bytes():
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise RuntimeError(f"视频文件超过 {config.GEMINI_VIDEO_MAX_MB:g}MB，请改用更小文件或后续 Files API。")
                chunks.append(chunk)
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"视频 URL 无法读取（HTTP {exc.response.status_code}）：{exc.response.text[:200]}") from exc
    except Exception as exc:
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(f"视频 URL 读取失败：{exc}") from exc
    if not chunks:
        raise RuntimeError("视频 URL 没有返回有效文件内容。")
    return b"".join(chunks)


def _analysis_prompt() -> str:
    return (
        "你是“短视频分镜逆向工程师（Reverse Storyboard Engineer）”。\n"
        "请对我上传的视频做：逐句转写、逐句中文翻译、按分镜头拆解、画面内容描述、声音描述、约束与合规标注。\n"
        "严格输出 Markdown，不要输出 JSON，不要额外解释。\n\n"
        "输出0：全片统一设定卡，必须包含 primary_language、aspect_ratio、video_type、platform_hint、"
        "total_duration_sec、overall_tone、energy_level、speaking_style、speech_rate、persuasion_mode、"
        "emotion_curve、color_tone、lighting_style、atmosphere_keywords、visual_density、composition_bias、"
        "bgm_style、vocal_processing、sfx_density、forbidden_claims_risk、must_disclose。\n\n"
        "输出1：逐句脚本证据表，必须是 Markdown 表格，字段固定为："
        "| id | start_sec | end_sec | duration_sec | original_text | zh_translation | "
        "on_screen_text_seen | key_info_notes | clarity_notes |。\n"
        "每行一句原始台词。听不清写【听不清】。duration_sec 必须等于 end_sec - start_sec。\n\n"
        "输出2：分镜头逆向主表，必须是 Markdown 表格，每行一个 Shot，覆盖完整视频，不漏秒、不重复。"
        "Shot 以真实剪辑切点、画面变化、机位变化、任务切换为边界。"
        "字段固定为：| tk_video_id | shot_id | start_sec | end_sec | duration_sec | scene_group_id | "
        "scene_title_cn | shot_title_cn | shot_goal | aspect_ratio | video_type_tag | visual_content_description | "
        "location_setting | character_desc | emotion_state | action_blocking | product_desc | must_show | "
        "on_screen_text_graphics | camera_shot_size | camera_angle | camera_movement | composition_notes | "
        "lighting_atmosphere | color_grading | dialogue_vo_original | dialogue_vo_zh | language_style | "
        "emphasis_notes | audio_bgm | audio_sfx | ambient_sound | editing_transition | pacing_notes | "
        "constraints_real_shoot | constraints_compliance | reverse_constraints | assets_needed | sentence_mapping | "
        "mapping_notes |。\n"
        "visual_content_description 必须写清楚看见什么、动作如何变化、环境是什么，不要写生成提示词。\n"
        "dialogue_vo_original 和 dialogue_vo_zh 只能拼接对应句子，不要润色。\n\n"
        "输出3：自检清单，检查 Shot 是否覆盖完整视频、时间是否递增、duration 是否正确、"
        "台词是否忠实、句子映射是否完整、价格/规格/优惠/购买方式是否提取。\n\n"
        "全局硬约束："
        "1）每个 Shot 的口播台词字段不超过 15 个词；过长时允许概括。\n"
        "2）Shot 总数不超过 10 个；如果真实镜头更多，请合理合并到 10 个以内，保证信息不丢失。\n"
        "3）本步骤不输出可直接用于生成视频的提示词，只输出可读、可复刻、可再加工的内容描述。"
    )


def _guess_mime_type(url: str) -> str:
    clean = url.split("?", 1)[0].split("#", 1)[0]
    guessed, _ = mimetypes.guess_type(clean)
    if guessed and guessed.startswith("video/"):
        return guessed
    return config.GEMINI_VIDEO_DEFAULT_MIME_TYPE


def _extract_response_text(data: Dict[str, Any]) -> str:
    if not isinstance(data, dict):
        return ""
    if isinstance(data.get("output_text"), str):
        return data["output_text"].strip()

    chunks: List[str] = []
    for key in ("outputs", "steps"):
        value = data.get(key)
        if isinstance(value, list):
            for item in value:
                chunks.extend(_texts_from_node(item))

    candidates = data.get("candidates")
    if isinstance(candidates, list):
        for candidate in candidates:
            chunks.extend(_texts_from_node(candidate))

    return "\n".join(part.strip() for part in chunks if part and part.strip())


def _texts_from_node(node: Any) -> List[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, list):
        out: List[str] = []
        for item in node:
            out.extend(_texts_from_node(item))
        return out
    if not isinstance(node, dict):
        return []

    out: List[str] = []
    text = node.get("text")
    if isinstance(text, str):
        out.append(text)
    for key in ("content", "parts", "outputs", "candidates"):
        value = node.get(key)
        if isinstance(value, (list, dict)):
            out.extend(_texts_from_node(value))
    return out


def _to_extracted_post(data: Dict[str, Any], *, source_url: str, platform: str) -> ExtractedPost:
    title = _text(data.get("title")) or "视频内容分析"
    analysis_markdown = _text(data.get("analysis_markdown"))
    transcript = _text(data.get("transcript"))
    visual_summary = _text(data.get("visual_summary"))
    scene_summary = _text(data.get("scene_summary"))
    key_points = _string_list(data.get("key_points"))
    screen_text = _string_list(data.get("screen_text"))
    confidence_notes = _string_list(data.get("confidence_notes"))
    summary = _text(data.get("summary"))
    tags = _string_list(data.get("tags"))[:12]
    cover_description = _text(data.get("cover_description"))

    body_parts = []
    if analysis_markdown:
        body_parts.append(analysis_markdown)
    if transcript:
        body_parts.append("【视频口播/字幕】\n" + transcript)
    if visual_summary:
        body_parts.append("【画面信息】\n" + visual_summary)
    if scene_summary:
        body_parts.append("【场景顺序】\n" + scene_summary)
    if key_points:
        body_parts.append("【核心要点】\n" + "\n".join(f"- {item}" for item in key_points))
    if screen_text:
        body_parts.append("【画面文字】\n" + "\n".join(f"- {item}" for item in screen_text))
    if summary and not body_parts:
        body_parts.append("【视频摘要】\n" + summary)
    if confidence_notes:
        body_parts.append("【识别备注】\n" + "\n".join(f"- {item}" for item in confidence_notes))

    body = "\n\n".join(body_parts).strip()
    if not body and not title:
        raise RuntimeError("Gemini 已返回结果，但没有提取到标题或正文。")

    return ExtractedPost(
        platform=platform or "video",
        source_url=source_url,
        title=title,
        body=body,
        tags=tags,
        author=Author(),
        images=[],
        video=VideoInfo(transcript=transcript or summary or None),
        metrics=Metrics(),
        raw={
            "source": "gemini_video",
            "model": config.GEMINI_VIDEO_MODEL,
            "cover_description": cover_description,
            "data": data,
        },
        fetched_at=now_iso(),
        needs_manual=False,
    )


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _string_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        raw = re.split(r"[\n,，;；]+", value)
    elif isinstance(value, list):
        raw = value
    else:
        raw = [value]
    out: List[str] = []
    for item in raw:
        text = _text(item)
        if text and text not in out:
            out.append(text)
    return out


def _gemini_http_error(resp: httpx.Response) -> str:
    message = resp.text
    try:
        data = resp.json()
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict) and error.get("message"):
                message = str(error["message"])
    except Exception:
        pass
    return f"Gemini 视频理解失败（HTTP {resp.status_code}）：{message[:500]}"
