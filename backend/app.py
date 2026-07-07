"""FastAPI 应用：托管前端 + 「抽取 / 生成」API。

运行：uvicorn backend.app:app --reload   （在项目根目录执行）
"""

import logging
import ipaddress
import socket
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from backend import (
    audio_transcription_service,
    config,
    extraction_service,
    gemini_video_service,
    history_store,
    jobs,
    pipeline_jobs,
    skill_runtime,
)
from backend.models import (
    ExtractedPost,
    ExtractRequest,
    GeneratedPost,
    GenerateRequest,
    PipelineRunRequest,
    RunRequest,
    VideoAnalyzeRequest,
)
from backend.scrapers.factory import detect_platform
from backend.scrapers.manual import build_from_manual

app = FastAPI(title="模拟社交平台帖子仿写生成", version="0.1.0")
log = logging.getLogger("uvicorn.error")

_IMAGE_PROXY_MAX_BYTES = 15 * 1024 * 1024
_IMAGE_PROXY_TIMEOUT = 30.0


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm_provider": config.LLM_PROVIDER,
        "n8n_enabled": bool(config.N8N_WEBHOOK_URL),
        "pipeline": {
            "extract_workflow": bool(config.N8N_EXTRACT_WEBHOOK_URL),
            "rewrite_workflow": bool(config.N8N_REWRITE_WEBHOOK_URL),
            "image_workflow": bool(config.IMAGE_GENERATION_API_URL),
            "image_edit_workflow": bool(config.IMAGE_EDIT_API_URL),
            "video_workflow": bool(config.N8N_VIDEO_WEBHOOK_URL),
            "gemini_video_enabled": bool(config.GEMINI_VIDEO_AUTO_EXTRACT and config.GEMINI_API_KEY),
            "gemini_video_model": config.GEMINI_VIDEO_MODEL,
            "audio_transcription_enabled": audio_transcription_service.is_enabled(),
            "audio_transcription_provider": config.AUDIO_TRANSCRIPTION_PROVIDER,
            "audio_transcription_model": (
                config.ALIYUN_TINGWU_TRANSCRIPTION_MODEL
                if config.AUDIO_TRANSCRIPTION_PROVIDER == "aliyun_tingwu"
                else config.AUDIO_TRANSCRIPTION_MODEL
            ),
            "ffmpeg_available": audio_transcription_service.ffmpeg_available(),
            "tikhub_enabled": bool(config.TIKHUB_API_KEY),
            "jizhile_enabled": bool(config.JIZHILE_API_KEY),
        },
    }


@app.get("/api/sample")
def sample():
    """返回一份样例抽取数据，供前端「填充样例」按钮使用（无网络也能演示）。"""
    try:
        return extraction_service.load_sample()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="无样例数据")


@app.post("/api/extract", response_model=ExtractedPost)
def extract(req: ExtractRequest):
    """抓取链接内容 → 归一化 ExtractedPost。失败则 needs_manual=true。"""
    platform = req.platform if req.platform and req.platform != "auto" else detect_platform(req.url or "")

    # 1) 用户已手动粘贴 → 直接采用（兜底，永远可用）
    if req.manual and (req.manual.body or req.manual.title):
        return build_from_manual(req.manual, req.url, platform)

    # 2) 既无链接也无手动内容
    if not req.url:
        raise HTTPException(status_code=400, detail="请提供链接 url，或手动粘贴 manual 内容。")

    # 3) 走统一抽取服务；任何异常都回退到 needs_manual
    return extraction_service.extract_from_url(
        req.url,
        platform_hint=req.platform,
        source_type=req.source_type,
    )


@app.post("/api/video/analyze", response_model=ExtractedPost)
def analyze_video(req: VideoAnalyzeRequest):
    """Gemini 视频理解：视频 URL / YouTube URL → ExtractedPost。"""
    try:
        return gemini_video_service.analyze_video_url(
            req.video_url,
            source_url=req.source_url or req.video_url,
            platform=req.platform or detect_platform(req.source_url or req.video_url) or "video",
            mime_type=req.mime_type,
        )
    except RuntimeError as exc:
        if "GEMINI_API_KEY" in str(exc):
            raise HTTPException(status_code=400, detail=str(exc))
        log.exception("video analyze failed")
        raise HTTPException(status_code=502, detail=f"视频理解失败：{exc}")
    except Exception as exc:
        log.exception("video analyze failed")
        raise HTTPException(status_code=502, detail=f"视频理解失败：{exc}")


@app.get("/api/video/transcription/{task_id}")
def video_transcription_status(
    task_id: str,
    video_url: str = Query("", alias="video_url"),
    source_url: str = Query("", alias="source_url"),
    platform: str = Query("video", alias="platform"),
):
    """Check an existing Tongyi Tingwu transcription task once."""
    try:
        return audio_transcription_service.check_aliyun_tingwu_task(
            task_id,
            video_url=video_url,
            source_url=source_url or video_url,
            platform=platform or "video",
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    except Exception as exc:
        log.exception("video transcription status failed")
        raise HTTPException(status_code=502, detail=f"视频音频转写状态查询失败：{exc}")


@app.post("/api/generate", response_model=GeneratedPost)
def generate(req: GenerateRequest):
    """对抽取结果执行 Skill 仿写 → GeneratedPost。"""
    if not (req.extracted.body or req.extracted.title):
        raise HTTPException(status_code=400, detail="缺少可用于生成的内容（title / body 至少其一）。")
    try:
        return skill_runtime.generate_post(req.extracted, req.options)
    except Exception as exc:
        log.exception("generate failed")
        raise HTTPException(status_code=502, detail=f"生成失败：{exc}")


@app.post("/api/run")
def run(req: RunRequest):
    """创建带进度的生成任务，立即返回 jobId；前端轮询 /api/jobs/{id}。"""
    if not (req.extracted.body or req.extracted.title):
        raise HTTPException(status_code=400, detail="缺少可用于生成的内容（title / body 至少其一）。")
    job_id = jobs.start_job(req.extracted, req.options, req.provider)
    return {"jobId": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在或已过期。")
    return job


@app.post("/api/pipeline/run")
def pipeline_run(req: PipelineRunRequest):
    """一键流水线：URL/编辑信息 → 多次裂变 → 图片生成 → 成品整合。"""
    url = (req.url or "").strip()
    if not url and req.extracted is None:
        raise HTTPException(status_code=400, detail="请先粘贴链接，或填写左下角提取信息。")
    job_id = pipeline_jobs.start_job(
        url=url or None,
        platform=req.platform,
        source_type=req.source_type,
        options=req.options,
        provider=req.provider,
        extracted=req.extracted,
        variant_count=req.variant_count,
    )
    return {"jobId": job_id}


@app.get("/api/pipeline/jobs/{job_id}")
def pipeline_job_status(job_id: str):
    job = pipeline_jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在或已过期。")
    return job


@app.get("/api/pipeline/demo")
def pipeline_demo():
    """返回一份「已生成好」的固定成品，供前端案例演示一条龙重放整个流程。"""
    try:
        return extraction_service.load_demo_artifact()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="无演示成品数据")


@app.get("/api/pipeline/history")
def pipeline_history():
    """历史生成记录列表（摘要，按时间倒序）。"""
    return {"items": history_store.list_records()}


@app.get("/api/pipeline/history/{job_id}")
def pipeline_history_detail(job_id: str):
    """单条历史记录的完整成品，供前端回看。"""
    record = history_store.get_record(job_id)
    if record is None:
        raise HTTPException(status_code=404, detail="历史记录不存在。")
    return record


@app.delete("/api/pipeline/history/{job_id}")
def pipeline_history_delete(job_id: str):
    """删除一条历史记录（仅删本地文本记录，图片本就在远程）。"""
    if not history_store.delete_record(job_id):
        raise HTTPException(status_code=404, detail="历史记录不存在。")
    return {"deleted": job_id}


@app.get("/api/images/proxy")
def proxy_generated_image(
    url: str = Query(..., min_length=1),
    download: int = Query(0),
):
    """Fetch generated images through the app origin so the browser can copy them."""
    target_url = url.strip()
    parsed = urlparse(target_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(status_code=400, detail="图片地址无效。")
    if not pipeline_jobs.has_generated_image_url(target_url) and not _is_public_http_url(parsed):
        raise HTTPException(status_code=403, detail="只能复制当前生成结果或公网图片。")

    import httpx

    chunks = []
    total = 0
    try:
        with httpx.stream(
            "GET",
            target_url,
            follow_redirects=True,
            timeout=_IMAGE_PROXY_TIMEOUT,
            headers={"User-Agent": "RedBookGenerator/0.1"},
        ) as resp:
            resp.raise_for_status()
            media_type = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
            if not media_type.startswith("image/"):
                raise HTTPException(status_code=415, detail="目标地址返回的不是图片。")

            for chunk in resp.iter_bytes():
                if not chunk:
                    continue
                total += len(chunk)
                if total > _IMAGE_PROXY_MAX_BYTES:
                    raise HTTPException(status_code=413, detail="图片过大，无法复制到剪贴板。")
                chunks.append(chunk)
    except HTTPException:
        raise
    except httpx.HTTPStatusError as exc:
        raise HTTPException(status_code=502, detail=f"图片下载失败（HTTP {exc.response.status_code}）。")
    except Exception as exc:
        log.exception("image proxy failed")
        raise HTTPException(status_code=502, detail=f"图片下载失败：{exc}")

    headers = {"Cache-Control": "private, max-age=300"}
    if download:
        ext = media_type.split("/")[-1].split("+")[0] or "png"
        if ext == "jpeg":
            ext = "jpg"
        headers["Content-Disposition"] = f'attachment; filename="post-image.{ext}"'
    return Response(
        content=b"".join(chunks),
        media_type=media_type,
        headers=headers,
    )


def _is_public_http_url(parsed) -> bool:
    hostname = parsed.hostname
    if not hostname:
        return False

    try:
        addresses = socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        return False

    for address in addresses:
        ip = ipaddress.ip_address(address[4][0])
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return False
    return bool(addresses)


# ---- 历史记录本地图片托管（base64 图片落盘后从这里访问）----
# 必须在 "/" 之前挂载，否则会被前端静态目录的 catch-all 抢先匹配。
history_store.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
app.mount(
    history_store.MEDIA_URL_PREFIX,
    StaticFiles(directory=str(history_store.MEDIA_DIR)),
    name="history-media",
)

# ---- 前端静态托管（必须放在所有 /api 路由之后）----
# html=True 时，访问 "/" 自动返回 frontend/index.html。
app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIR), html=True), name="frontend")
