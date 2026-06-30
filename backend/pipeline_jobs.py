"""一键生成流水线：信息抓取 → 文案替换 → 图片生成 → 成品整合。"""
import threading
import time
import uuid
from typing import Any, Dict, List, Optional

from backend import config, extraction_service, image_service, skill_runtime
from backend.models import ExtractedPost, GenerateOptions, GeneratedPost

PIPELINE_JOBS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()

_STAGE_WEIGHTS = {"extract": 30, "rewrite": 40, "images": 30}


def _new_stages() -> List[Dict[str, Any]]:
    return [
        {
            "id": "extract",
            "name": "信息抓取",
            "status": "pending",
            "percent": 0,
            "message": "等待链接进入抓取工作流",
            "output": None,
        },
        {
            "id": "rewrite",
            "name": "文案替换",
            "status": "pending",
            "percent": 0,
            "message": "等待 DeepSeek 文案工作流",
            "output": None,
        },
        {
            "id": "images",
            "name": "图片生成",
            "status": "pending",
            "percent": 0,
            "message": "等待图片生成接口",
            "output": None,
        },
    ]


def get_job(job_id: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        job = PIPELINE_JOBS.get(job_id)
        return _copy_job(job) if job else None


def start_job(url: str, options: Optional[GenerateOptions] = None, provider: Optional[str] = None) -> str:
    job_id = uuid.uuid4().hex[:12]
    with _LOCK:
        PIPELINE_JOBS[job_id] = {
            "id": job_id,
            "status": "running",
            "percent": 0,
            "current_stage": "extract",
            "message": "流水线已创建",
            "stages": _new_stages(),
            "artifact": None,
            "error": None,
            "created_at": time.time(),
        }
    thread = threading.Thread(target=_run, args=(job_id, url, options, provider), daemon=True)
    thread.start()
    return job_id


def _run(job_id: str, url: str, options: Optional[GenerateOptions], provider: Optional[str]) -> None:
    try:
        _stage(job_id, "extract", status="running", percent=8, message="正在把链接交给信息抓取工作流…")
        time.sleep(0.25)
        extracted = _extract(url)
        if extracted.needs_manual:
            note = (extracted.raw or {}).get("note") or "未抓取到可用于生成的内容"
            raise RuntimeError(note)
        _stage(
            job_id,
            "extract",
            status="done",
            percent=100,
            message="信息抓取完成",
            output=_extract_output(extracted),
        )

        _stage(job_id, "rewrite", status="running", percent=12, message="正在装配 DeepSeek 文案提示词…")
        time.sleep(0.25)
        generated, used_provider, fallback_note = _rewrite(extracted, options, provider)
        _stage(
            job_id,
            "rewrite",
            status="done",
            percent=100,
            message=f"文案替换完成，使用 {used_provider}",
            output=_rewrite_output(generated, fallback_note),
        )

        _stage(job_id, "images", status="running", percent=10, message="正在生成 2-4 张图的提示词与 API 请求…")
        time.sleep(0.25)
        image_bundle = image_service.generate_images(generated, extracted, count=4)
        msg = "图片生成接口已返回结果" if image_bundle.get("api_ready") else "图片 API 待接入，已生成请求参数与占位图位"
        _stage(
            job_id,
            "images",
            status="done",
            percent=100,
            message=msg,
            output={
                "mode": image_bundle.get("mode"),
                "count": len(image_bundle.get("images") or []),
                "api_ready": image_bundle.get("api_ready"),
                "error": image_bundle.get("error"),
            },
        )

        artifact = _artifact(extracted, generated, image_bundle, used_provider, fallback_note)
        _finish(job_id, artifact)
    except Exception as exc:
        _fail(job_id, str(exc))


def _extract(url: str) -> ExtractedPost:
    if config.N8N_EXTRACT_WEBHOOK_URL:
        try:
            data = _post_json(config.N8N_EXTRACT_WEBHOOK_URL, {"url": url})
            extracted_data = data.get("extracted") if isinstance(data, dict) else data
            if isinstance(extracted_data, dict):
                return ExtractedPost(**extracted_data)
        except Exception:
            # TikHub/local scraper remains the fallback so the app still works while n8n is being wired.
            pass
    return extraction_service.extract_from_url(url)


def _rewrite(
    extracted: ExtractedPost,
    options: Optional[GenerateOptions],
    provider: Optional[str],
) -> tuple[GeneratedPost, str, Optional[str]]:
    primary = provider or config.LLM_PROVIDER or ("n8n" if config.N8N_REWRITE_WEBHOOK_URL else "deepseek")
    if primary == "deepseek" and not config.DEEPSEEK_API_KEY:
        primary = config.LLM_PROVIDER or "mock"

    try:
        return skill_runtime.generate_post(extracted, options, provider=primary), primary, None
    except Exception as exc:
        fallback = "deepseek" if config.DEEPSEEK_API_KEY and primary != "deepseek" else "mock"
        generated = skill_runtime.generate_post(extracted, options, provider=fallback)
        return generated, fallback, f"{primary} 文案工作流失败（{exc}），已回退 {fallback}"


def _post_json(url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    import httpx

    resp = httpx.post(url, json=payload, timeout=config.N8N_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError("n8n 返回的不是 JSON 对象")
    return data


def _stage(
    job_id: str,
    stage_id: str,
    *,
    status: str,
    percent: int,
    message: str,
    output: Optional[Dict[str, Any]] = None,
) -> None:
    with _LOCK:
        job = PIPELINE_JOBS.get(job_id)
        if not job:
            return
        for stage in job["stages"]:
            if stage["id"] == stage_id:
                stage.update({"status": status, "percent": percent, "message": message})
                if output is not None:
                    stage["output"] = output
        job["current_stage"] = stage_id
        job["message"] = message
        job["percent"] = _overall_percent(job["stages"])


def _finish(job_id: str, artifact: Dict[str, Any]) -> None:
    with _LOCK:
        job = PIPELINE_JOBS.get(job_id)
        if not job:
            return
        job.update({
            "status": "done",
            "percent": 100,
            "current_stage": "done",
            "message": "成品已整合完成",
            "artifact": artifact,
        })


def _fail(job_id: str, message: str) -> None:
    with _LOCK:
        job = PIPELINE_JOBS.get(job_id)
        if not job:
            return
        current = job.get("current_stage")
        for stage in job["stages"]:
            if stage["id"] == current:
                stage.update({"status": "error", "message": message})
        job.update({"status": "error", "message": message, "error": message})


def _overall_percent(stages: List[Dict[str, Any]]) -> int:
    total = 0
    for stage in stages:
        total += int(stage.get("percent") or 0) * _STAGE_WEIGHTS[stage["id"]] / 100
    return min(99, int(total))


def _extract_output(extracted: ExtractedPost) -> Dict[str, Any]:
    metrics = extracted.metrics.model_dump() if extracted.metrics else {}
    return {
        "platform": extracted.platform,
        "title": extracted.title,
        "body_preview": extracted.body[:120],
        "tags": extracted.tags,
        "images_count": len(extracted.images or []),
        "author": extracted.author.name if extracted.author else None,
        "metrics": metrics,
    }


def _rewrite_output(generated: GeneratedPost, fallback_note: Optional[str]) -> Dict[str, Any]:
    return {
        "title": generated.title,
        "body": generated.body,
        "tags": generated.tags,
        "image_prompts": generated.image_prompts,
        "fallback": fallback_note,
    }


def _artifact(
    extracted: ExtractedPost,
    generated: GeneratedPost,
    image_bundle: Dict[str, Any],
    provider: str,
    fallback_note: Optional[str],
) -> Dict[str, Any]:
    tags = " ".join(f"#{tag}" for tag in generated.tags)
    final_text = f"{generated.title}\n\n{generated.body}\n\n{tags}".strip()
    return {
        "provider": provider,
        "fallback": fallback_note,
        "extracted": extracted.model_dump(),
        "copy": generated.model_dump(),
        "images": image_bundle.get("images") or [],
        "image_request": image_bundle.get("request"),
        "image_mode": image_bundle.get("mode"),
        "image_api_ready": image_bundle.get("api_ready"),
        "final_text": final_text,
    }


def _copy_job(job: Dict[str, Any]) -> Dict[str, Any]:
    return {
        **job,
        "stages": [dict(stage) for stage in job.get("stages", [])],
        "artifact": dict(job["artifact"]) if isinstance(job.get("artifact"), dict) else job.get("artifact"),
    }
