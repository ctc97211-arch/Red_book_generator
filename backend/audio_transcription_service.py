"""Audio transcription for downloadable social-post videos.

The service keeps provider details behind environment variables so API keys can
be added later without changing application code.
"""
import logging
import mimetypes
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from backend import config
from backend.models import Author, ExtractedPost, Metrics, VideoInfo
from backend.scrapers.base import now_iso
from backend.scrapers.factory import detect_platform

log = logging.getLogger("uvicorn.error")
_ALIYUN_TINGWU_DONE_STATUSES = {"COMPLETED", "SUCCESS", "SUCCEEDED"}
_ALIYUN_TINGWU_FAILED_STATUSES = {"FAILED", "INVALID", "ERROR"}


class TranscriptionPendingError(RuntimeError):
    """Raised when an async provider accepted the task but has not finished yet."""

    def __init__(self, task_id: str, task_status: str, timeout_seconds: float):
        self.task_id = task_id
        self.task_status = task_status
        self.timeout_seconds = timeout_seconds
        super().__init__(
            "通义听悟任务仍在处理中，网页端已停止等待，避免一直卡在视频解析。"
            f"TaskId={task_id}，当前状态={task_status}，已等待 {timeout_seconds:g}s。"
            "如果这个任务长时间保持 ONGOING，常见原因是视频 URL 阿里云侧访问不稳定、视频文件过长/格式特殊，或通义听悟队列拥堵。"
        )


def is_enabled() -> bool:
    """Return True when automatic audio transcription has enough config to run."""
    if not config.AUDIO_TRANSCRIPTION_AUTO_EXTRACT:
        return False
    if _provider() == "aliyun_tingwu":
        return bool(
            config.ALIYUN_TINGWU_ACCESS_KEY_ID
            and config.ALIYUN_TINGWU_ACCESS_KEY_SECRET
            and config.ALIYUN_TINGWU_APP_KEY
            and config.ALIYUN_TINGWU_ENDPOINT
        )
    return bool(config.AUDIO_TRANSCRIPTION_API_URL and config.AUDIO_TRANSCRIPTION_API_KEY)


def ffmpeg_available() -> bool:
    return bool(_ffmpeg_path())


def transcribe_video_url(
    video_url: str,
    *,
    source_url: Optional[str] = None,
    platform: Optional[str] = None,
) -> ExtractedPost:
    """Download a video, extract its audio with ffmpeg, then call the ASR API."""
    url = (video_url or "").strip()
    if not url:
        raise ValueError("缺少 video_url。")
    if not is_enabled():
        if _provider() == "aliyun_tingwu":
            raise RuntimeError(
                "未配置 ALIYUN_TINGWU_ACCESS_KEY_ID、ALIYUN_TINGWU_ACCESS_KEY_SECRET 或 ALIYUN_TINGWU_APP_KEY。"
            )
        raise RuntimeError("未配置 AUDIO_TRANSCRIPTION_API_URL 或 AUDIO_TRANSCRIPTION_API_KEY。")

    if _provider() == "aliyun_tingwu":
        result = _call_aliyun_tingwu(url)
        return _to_extracted_post(
            result,
            video_url=url,
            source_url=source_url or url,
            platform=platform or detect_platform(source_url or url) or "video",
        )

    with tempfile.TemporaryDirectory(prefix="redbook-audio-") as tmp_dir:
        workdir = Path(tmp_dir)
        video_path = workdir / "source_video.mp4"
        audio_path = workdir / "audio.mp3"
        _download_video(url, video_path)
        _extract_audio(video_path, audio_path)
        result = _call_transcription_api(audio_path)

    return _to_extracted_post(
        result,
        video_url=url,
        source_url=source_url or url,
        platform=platform or detect_platform(source_url or url) or "video",
    )


def _download_video(video_url: str, target: Path) -> None:
    max_bytes = int(config.AUDIO_TRANSCRIPTION_MAX_MB * 1024 * 1024)
    headers = {"User-Agent": "RedBookGenerator/0.1"}
    chunks: List[bytes] = []
    total = 0
    try:
        with httpx.stream(
            "GET",
            video_url,
            follow_redirects=True,
            timeout=config.AUDIO_TRANSCRIPTION_TIMEOUT,
            headers=headers,
        ) as resp:
            resp.raise_for_status()
            content_length = resp.headers.get("content-length")
            if content_length and int(content_length) > max_bytes:
                raise RuntimeError(f"视频文件超过 {config.AUDIO_TRANSCRIPTION_MAX_MB:g}MB，无法进行音频转写。")
            for chunk in resp.iter_bytes():
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise RuntimeError(f"视频文件超过 {config.AUDIO_TRANSCRIPTION_MAX_MB:g}MB，无法进行音频转写。")
                chunks.append(chunk)
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"视频 URL 无法读取（HTTP {exc.response.status_code}）：{exc.response.text[:200]}") from exc
    except Exception as exc:
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(f"视频 URL 读取失败：{exc}") from exc

    if not chunks:
        raise RuntimeError("视频 URL 没有返回有效文件内容。")
    target.write_bytes(b"".join(chunks))


def _extract_audio(video_path: Path, audio_path: Path) -> None:
    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        raise RuntimeError("未找到 ffmpeg，无法从视频里提取音频。请安装 ffmpeg 或配置 FFMPEG_BIN。")

    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(config.AUDIO_TRANSCRIPTION_SAMPLE_RATE),
        "-b:a",
        config.AUDIO_TRANSCRIPTION_BITRATE,
        str(audio_path),
    ]
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=config.AUDIO_TRANSCRIPTION_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("ffmpeg 提取音频超时。") from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(f"ffmpeg 提取音频失败：{detail[:500]}")
    if not audio_path.exists() or audio_path.stat().st_size <= 0:
        raise RuntimeError("ffmpeg 没有生成有效音频文件。")


def _call_transcription_api(audio_path: Path) -> Dict[str, Any]:
    headers = _auth_headers()
    data: Dict[str, str] = {}
    if config.AUDIO_TRANSCRIPTION_MODEL:
        data["model"] = config.AUDIO_TRANSCRIPTION_MODEL
    if config.AUDIO_TRANSCRIPTION_LANGUAGE:
        data["language"] = config.AUDIO_TRANSCRIPTION_LANGUAGE
    if config.AUDIO_TRANSCRIPTION_RESPONSE_FORMAT:
        data["response_format"] = config.AUDIO_TRANSCRIPTION_RESPONSE_FORMAT

    mime_type = mimetypes.guess_type(str(audio_path))[0] or "audio/mpeg"
    with audio_path.open("rb") as audio_file:
        files = {
            config.AUDIO_TRANSCRIPTION_FILE_FIELD: (
                audio_path.name,
                audio_file,
                mime_type,
            )
        }
        try:
            resp = httpx.post(
                config.AUDIO_TRANSCRIPTION_API_URL,
                headers=headers,
                data=data,
                files=files,
                timeout=config.AUDIO_TRANSCRIPTION_TIMEOUT,
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise RuntimeError(
                f"音频转写 API 失败（HTTP {exc.response.status_code}）：{exc.response.text[:500]}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"音频转写 API 请求失败：{exc}") from exc

    try:
        parsed = resp.json()
    except ValueError:
        parsed = {"text": resp.text.strip()}
    if not isinstance(parsed, dict):
        parsed = {"text": str(parsed)}
    return parsed


def _call_aliyun_tingwu(file_url: str) -> Dict[str, Any]:
    """Create a Tongyi Tingwu offline task and return its transcription payload."""
    try:
        from alibabacloud_tea_openapi import models as open_api_models
        from alibabacloud_tingwu20230930 import models as tingwu_models
        from alibabacloud_tingwu20230930.client import Client as TingwuClient
    except ImportError as exc:
        raise RuntimeError(
            "未安装通义听悟 Python SDK，请先执行 pip install alibabacloud-tingwu20230930。"
        ) from exc

    client = _aliyun_tingwu_client()
    transcription = tingwu_models.CreateTaskRequestParametersTranscription(
        output_level=config.ALIYUN_TINGWU_OUTPUT_LEVEL,
        diarization_enabled=config.ALIYUN_TINGWU_DIARIZATION_ENABLED,
        model=config.ALIYUN_TINGWU_TRANSCRIPTION_MODEL or None,
    )
    request = tingwu_models.CreateTaskRequest(
        app_key=config.ALIYUN_TINGWU_APP_KEY or None,
        type="offline",
        input=tingwu_models.CreateTaskRequestInput(
            file_url=file_url,
            source_language=config.ALIYUN_TINGWU_SOURCE_LANGUAGE or "cn",
            task_key=f"redbook-{uuid.uuid4().hex}",
        ),
        parameters=tingwu_models.CreateTaskRequestParameters(transcription=transcription),
    )

    try:
        response = client.create_task(request)
        _assert_tingwu_response_ok(getattr(response, "body", None), "创建通义听悟任务")
    except Exception as exc:
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(_format_aliyun_tingwu_error(exc, "创建通义听悟任务")) from None

    data = getattr(getattr(response, "body", None), "data", None)
    task_id = getattr(data, "task_id", None) or _sdk_map_value(data, "TaskId")
    if not task_id:
        raise RuntimeError("通义听悟创建任务成功，但响应里没有 TaskId。")
    log.info("aliyun tingwu task created: task_id=%s", task_id)

    return _poll_aliyun_tingwu_task(client, str(task_id))


def _poll_aliyun_tingwu_task(client: Any, task_id: str) -> Dict[str, Any]:
    deadline = time.monotonic() + config.ALIYUN_TINGWU_TASK_TIMEOUT
    interval = max(1.0, config.ALIYUN_TINGWU_POLL_INTERVAL)
    last_status = "UNKNOWN"
    last_info: Dict[str, Any] = {}

    while time.monotonic() < deadline:
        data, last_info, last_status = _query_aliyun_tingwu_task(client, task_id)
        log.info("aliyun tingwu task status: task_id=%s status=%s", task_id, last_status or "UNKNOWN")
        if last_status in _ALIYUN_TINGWU_DONE_STATUSES:
            return _completed_aliyun_tingwu_payload(task_id, data, last_info, last_status)
        if last_status in _ALIYUN_TINGWU_FAILED_STATUSES:
            error_code = getattr(data, "error_code", None) or last_info.get("ErrorCode")
            error_message = getattr(data, "error_message", None) or last_info.get("ErrorMessage")
            detail = "：".join(part for part in [str(error_code or ""), str(error_message or "")] if part)
            raise RuntimeError(f"通义听悟任务失败（{last_status}）{detail}")

        time.sleep(interval)

    raise TranscriptionPendingError(task_id, last_status, config.ALIYUN_TINGWU_TASK_TIMEOUT)


def check_aliyun_tingwu_task(
    task_id: str,
    *,
    video_url: str = "",
    source_url: str = "",
    platform: str = "video",
) -> Dict[str, Any]:
    """Check one Tingwu task once; intended for browser polling."""
    if _provider() != "aliyun_tingwu":
        raise RuntimeError("当前音频转写 provider 不是 aliyun_tingwu。")
    if not is_enabled():
        raise RuntimeError("通义听悟未配置完整 AccessKey/AppKey。")

    client = _aliyun_tingwu_client()
    data, task_info, task_status = _query_aliyun_tingwu_task(client, task_id)
    if task_status in _ALIYUN_TINGWU_DONE_STATUSES:
        payload = _completed_aliyun_tingwu_payload(task_id, data, task_info, task_status)
        transcript = _extract_transcript_text(payload)
        extracted = _to_extracted_post(
            payload,
            video_url=video_url,
            source_url=source_url or video_url,
            platform=platform or "video",
        )
        return {
            "status": "done",
            "task_id": task_id,
            "task_status": task_status,
            "transcript": transcript,
            "extracted": extracted.model_dump(),
        }
    if task_status in _ALIYUN_TINGWU_FAILED_STATUSES:
        error_code = getattr(data, "error_code", None) or task_info.get("ErrorCode")
        error_message = getattr(data, "error_message", None) or task_info.get("ErrorMessage")
        detail = "：".join(part for part in [str(error_code or ""), str(error_message or "")] if part)
        return {
            "status": "failed",
            "task_id": task_id,
            "task_status": task_status,
            "error": f"通义听悟任务失败（{task_status}）{detail}",
        }
    return {
        "status": "pending",
        "task_id": task_id,
        "task_status": task_status or "UNKNOWN",
    }


def _aliyun_tingwu_client() -> Any:
    from alibabacloud_tea_openapi import models as open_api_models
    from alibabacloud_tingwu20230930.client import Client as TingwuClient

    return TingwuClient(
        open_api_models.Config(
            access_key_id=config.ALIYUN_TINGWU_ACCESS_KEY_ID,
            access_key_secret=config.ALIYUN_TINGWU_ACCESS_KEY_SECRET,
            region_id=config.ALIYUN_TINGWU_REGION_ID,
            endpoint=config.ALIYUN_TINGWU_ENDPOINT,
            read_timeout=int(config.AUDIO_TRANSCRIPTION_TIMEOUT * 1000),
            connect_timeout=30_000,
        )
    )


def _query_aliyun_tingwu_task(client: Any, task_id: str) -> tuple[Any, Dict[str, Any], str]:
    try:
        response = client.get_task_info(task_id)
        _assert_tingwu_response_ok(getattr(response, "body", None), "查询通义听悟任务")
    except Exception as exc:
        if isinstance(exc, RuntimeError):
            raise
        raise RuntimeError(_format_aliyun_tingwu_error(exc, "查询通义听悟任务")) from None

    data = getattr(getattr(response, "body", None), "data", None)
    task_info = _sdk_to_map(data)
    task_status = str(getattr(data, "task_status", None) or task_info.get("TaskStatus") or "").upper()
    return data, task_info, task_status


def _completed_aliyun_tingwu_payload(
    task_id: str,
    data: Any,
    task_info: Dict[str, Any],
    task_status: str,
) -> Dict[str, Any]:
    result = getattr(data, "result", None)
    result_map = _sdk_to_map(result)
    transcription_url = getattr(result, "transcription", None) or result_map.get("Transcription")
    if not transcription_url:
        raise RuntimeError("通义听悟任务已完成，但没有返回 Result.Transcription 转写结果地址。")
    transcription_payload = _fetch_transcription_json(str(transcription_url))
    transcript = _extract_transcript_text(transcription_payload)
    return {
        "text": transcript,
        "provider": "aliyun_tingwu",
        "task_id": task_id,
        "task_status": task_status,
        "transcription_url": transcription_url,
        "task_info": task_info,
        "data": transcription_payload,
    }


def _fetch_transcription_json(transcription_url: str) -> Dict[str, Any]:
    try:
        resp = httpx.get(
            transcription_url,
            follow_redirects=True,
            timeout=config.AUDIO_TRANSCRIPTION_TIMEOUT,
            headers={"User-Agent": "RedBookGenerator/0.1"},
        )
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(
            f"下载通义听悟转写结果失败（HTTP {exc.response.status_code}）：{exc.response.text[:500]}"
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"下载通义听悟转写结果失败：{exc}") from exc

    try:
        parsed = resp.json()
    except ValueError:
        parsed = {"text": resp.text.strip()}
    if not isinstance(parsed, dict):
        parsed = {"text": str(parsed)}
    return parsed


def _assert_tingwu_response_ok(body: Any, action: str) -> None:
    code = getattr(body, "code", None) if body is not None else None
    message = getattr(body, "message", None) if body is not None else None
    if code not in (None, "", 0, "0"):
        raise RuntimeError(f"{action}失败（Code={code}）：{message or '未知错误'}")


def _format_aliyun_tingwu_error(exc: Exception, action: str) -> str:
    text = str(exc)
    code = _extract_first(
        text,
        r"Error:\s*([A-Za-z0-9_.-]+)\s+code:",
        r"'Code':\s*'([^']+)'",
    )
    request_id = _extract_first(
        text,
        r"request id:\s*([A-Za-z0-9-]+)",
        r"'RequestId':\s*'([^']+)'",
    )
    permission = _extract_first(text, r"Action:\s*([A-Za-z0-9:*_.-]+)", r"'AuthAction':\s*'([^']+)'")

    if code == "Forbidden.NoPermission" or "Forbidden.NoPermission" in text:
        permission_text = f" {permission}" if permission else "通义听悟"
        request_text = f" RequestId={request_id}。" if request_id else ""
        return (
            f"{action}失败：当前 AccessKey 对应的 RAM 用户没有{permission_text}权限。"
            f"请在阿里云 RAM 控制台给该用户授权 AliyunTingwuFullAccess，"
            f"或至少授予创建/查询通义听悟任务所需权限。{request_text}"
        )

    known_message = {
        "BRK.InvalidTenant": "账号服务没有开通或者欠费。请在通义听悟控制台确认该账号已开通服务，并检查阿里云账户余额/欠费状态。",
        "BRK.OverdueTenant": "账号已欠费。请先充值或处理欠费后再调用通义听悟。",
        "BRK.InvalidService": "账号没有开通通义听悟服务。请先在通义听悟控制台开通服务。",
        "BRK.OverdueService": "账号服务已超配额。请检查试用额度、商用额度或套餐状态。",
        "BRK.InvalidAppKey": "项目 AppKey 无效。请确认 ALIYUN_TINGWU_APP_KEY 来自当前 AccessKey 所属账号下的通义听悟项目。",
        "BRK.ServiceLinkedRoleNotExist": "通义听悟服务关联角色不存在。请在控制台完成服务授权/角色授权后重试。",
    }.get(code)
    if known_message:
        request_text = f" RequestId={request_id}。" if request_id else ""
        return f"{action}失败（{code}）：{known_message}{request_text}"

    if code:
        request_text = f" RequestId={request_id}。" if request_id else ""
        return f"{action}失败（{code}）：{_truncate(text, 500)}{request_text}"
    return f"{action}失败：{_truncate(text, 500)}"


def _extract_first(text: str, *patterns: str) -> str:
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1).strip()
    return ""


def _truncate(text: str, limit: int) -> str:
    compact = " ".join(str(text or "").split())
    return compact if len(compact) <= limit else compact[:limit] + "..."


def _sdk_to_map(value: Any) -> Dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    to_map = getattr(value, "to_map", None)
    if callable(to_map):
        mapped = to_map()
        if isinstance(mapped, dict):
            return mapped
    return {}


def _sdk_map_value(value: Any, key: str) -> Any:
    return _sdk_to_map(value).get(key)


def _to_extracted_post(
    data: Dict[str, Any],
    *,
    video_url: str,
    source_url: str,
    platform: str,
) -> ExtractedPost:
    transcript = _extract_transcript_text(data)
    if not transcript:
        raise RuntimeError("音频转写 API 未返回 text/transcript 字段。")
    provider = data.get("provider") or _provider()
    model = (
        config.ALIYUN_TINGWU_TRANSCRIPTION_MODEL
        if provider == "aliyun_tingwu"
        else config.AUDIO_TRANSCRIPTION_MODEL
    )

    return ExtractedPost(
        platform=platform or "video",
        source_url=source_url,
        title="视频音频转写",
        body="【视频音频转写】\n" + transcript,
        tags=[],
        author=Author(),
        images=[],
        video=VideoInfo(url=video_url, transcript=transcript),
        metrics=Metrics(),
        raw={
            "source": "audio_transcription",
            "provider": provider,
            "model": model,
            "data": data,
        },
        fetched_at=now_iso(),
        needs_manual=False,
    )


def _extract_transcript_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        parts = [_extract_transcript_text(item) for item in value]
        return "\n".join(part for part in parts if part).strip()
    if not isinstance(value, dict):
        return str(value).strip()

    for key in ("text", "Text", "transcript", "Transcript", "output_text", "OutputText"):
        text = _extract_transcript_text(value.get(key))
        if text and not _looks_like_url(text):
            return text

    for key in ("sentences", "Sentences", "paragraphs", "Paragraphs"):
        text = _collect_transcript_segments(value.get(key))
        if text:
            return text

    segments = value.get("segments") or value.get("Segments")
    if isinstance(segments, list):
        parts = [_extract_transcript_text(item) for item in segments]
        text = "\n".join(part for part in parts if part).strip()
        if text:
            return text

    for key in ("result", "Result", "data", "Data", "output", "Output", "transcription", "Transcription"):
        text = _extract_transcript_text(value.get(key))
        if text and not _looks_like_url(text):
            return text

    return _collect_transcript_segments(value)


def _collect_transcript_segments(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        text = value.strip()
        return "" if _looks_like_url(text) else text
    if isinstance(value, list):
        return _join_transcript_parts(_collect_transcript_segments(item) for item in value)
    if not isinstance(value, dict):
        return ""

    parts: List[str] = []
    for key, item in value.items():
        lowered = str(key).lower()
        if lowered in {"text", "sentence", "content", "transcript", "output_text"}:
            text = _extract_transcript_text(item)
            if text and not _looks_like_url(text):
                parts.append(text)
            continue
        if lowered in {"sentences", "paragraphs", "segments", "transcription", "result", "data", "output"}:
            text = _collect_transcript_segments(item)
            if text:
                parts.append(text)
    return _join_transcript_parts(parts)


def _join_transcript_parts(parts: Any) -> str:
    seen = set()
    merged: List[str] = []
    for part in parts:
        text = str(part or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        merged.append(text)
    return "\n".join(merged).strip()


def _looks_like_url(text: str) -> bool:
    lowered = text.strip().lower()
    return lowered.startswith(("http://", "https://"))


def _auth_headers() -> Dict[str, str]:
    header_name = config.AUDIO_TRANSCRIPTION_API_KEY_HEADER
    key = config.AUDIO_TRANSCRIPTION_API_KEY
    if not header_name:
        return {}
    if header_name.lower() == "authorization" and not key.lower().startswith(("bearer ", "basic ")):
        key = f"Bearer {key}"
    return {header_name: key}


def _ffmpeg_path() -> str:
    configured = (config.FFMPEG_BIN or "").strip()
    if configured:
        return configured
    return shutil.which("ffmpeg") or ""


def _provider() -> str:
    return (config.AUDIO_TRANSCRIPTION_PROVIDER or "generic").strip().lower()
