"""Audio transcription for downloadable social-post videos.

The service keeps provider details behind environment variables so API keys can
be added later without changing application code.
"""
import mimetypes
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from backend import config
from backend.models import Author, ExtractedPost, Metrics, VideoInfo
from backend.scrapers.base import now_iso
from backend.scrapers.factory import detect_platform


def is_enabled() -> bool:
    """Return True when automatic audio transcription has enough config to run."""
    return bool(
        config.AUDIO_TRANSCRIPTION_AUTO_EXTRACT
        and config.AUDIO_TRANSCRIPTION_API_URL
        and config.AUDIO_TRANSCRIPTION_API_KEY
    )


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
        raise RuntimeError("未配置 AUDIO_TRANSCRIPTION_API_URL 或 AUDIO_TRANSCRIPTION_API_KEY。")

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
            "model": config.AUDIO_TRANSCRIPTION_MODEL,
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

    for key in ("text", "transcript", "transcription", "output_text"):
        text = _extract_transcript_text(value.get(key))
        if text:
            return text

    segments = value.get("segments")
    if isinstance(segments, list):
        parts = [_extract_transcript_text(item.get("text") if isinstance(item, dict) else item) for item in segments]
        text = "\n".join(part for part in parts if part).strip()
        if text:
            return text

    for key in ("result", "data", "output"):
        text = _extract_transcript_text(value.get(key))
        if text:
            return text
    return ""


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
