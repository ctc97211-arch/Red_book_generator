"""一键生成流水线：信息抓取/编辑信息 → 多次裂变 → 图片生成 → 成品整合。"""
import copy
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from backend import config, extraction_service, history_store, image_service, skill_runtime
from backend.models import ExtractedPost, GenerateOptions, GeneratedPost

PIPELINE_JOBS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()

_STAGE_WEIGHTS = {"extract": 25, "rewrite": 50, "images": 25}
_MAX_PARALLEL_VARIANTS = 4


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
            "name": "裂变生成",
            "status": "pending",
            "percent": 0,
            "message": "等待模型裂变",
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


def has_generated_image_url(url: str) -> bool:
    """Return True only for image URLs that came from completed pipeline artifacts."""
    clean_url = (url or "").strip()
    if not clean_url:
        return False

    with _LOCK:
        for job in PIPELINE_JOBS.values():
            if _artifact_has_image_url(job.get("artifact"), clean_url):
                return True
    return False


def start_job(
    url: Optional[str] = None,
    platform: Optional[str] = None,
    source_type: Optional[str] = None,
    options: Optional[GenerateOptions] = None,
    provider: Optional[str] = None,
    extracted: Optional[ExtractedPost] = None,
    variant_count: int = 1,
) -> str:
    job_id = uuid.uuid4().hex[:12]
    variant_count = max(1, min(int(variant_count or 1), 10))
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
            "variant_count": variant_count,
            "created_at": time.time(),
        }
    thread = threading.Thread(
        target=_run,
        args=(job_id, url, platform, source_type, extracted, options, provider, variant_count),
        daemon=True,
    )
    thread.start()
    return job_id


def _run(
    job_id: str,
    url: Optional[str],
    platform_hint: Optional[str],
    source_type: Optional[str],
    edited_extracted: Optional[ExtractedPost],
    options: Optional[GenerateOptions],
    provider: Optional[str],
    variant_count: int,
) -> None:
    # 跟踪「当前进行到哪一步 / 已拿到的提取信息」，失败时也能存下诊断记录。
    current_step = "extract"
    extracted: Optional[ExtractedPost] = None
    try:
        if edited_extracted is not None:
            _stage(job_id, "extract", status="running", percent=30, message="正在读取左下角编辑后的提取信息…")
        else:
            _stage(job_id, "extract", status="running", percent=8, message="正在把链接交给信息抓取工作流…")
        time.sleep(0.2)

        extracted = _extract(url, edited_extracted, platform_hint, source_type)
        if extracted.needs_manual and not (extracted.title or extracted.body):
            note = (extracted.raw or {}).get("note") or "未抓取到可用于生成的内容"
            raise RuntimeError(note)
        if not (extracted.title or extracted.body):
            raise RuntimeError("缺少可用于裂变的内容，请先提取或在左下角手动填写标题/正文。")

        options = skill_runtime.resolve_extra_prompt(extracted, options, provider)
        current_step = "rewrite"

        _stage(
            job_id,
            "extract",
            status="done",
            percent=100,
            message="提取信息已准备完成",
            output=_extract_output(extracted, source="edited" if edited_extracted is not None else "crawler"),
        )

        variants = _generate_variants_with_images(
            job_id,
            extracted,
            options,
            provider,
            variant_count,
        )

        _stage(
            job_id,
            "rewrite",
            status="done",
            percent=100,
            message=f"裂变生成完成，共 {variant_count} 条",
            output=_rewrite_output(variants),
        )
        current_step = "images"

        has_image_error = any(v.get("image_error") for v in variants)
        has_image_result = any(
            v.get("image_api_ready") and any(img.get("url") for img in (v.get("images") or []))
            for v in variants
        )
        if has_image_error:
            msg = "图片生成失败，已保留提示词和占位图"
        elif has_image_result:
            msg = "图片生成接口已返回结果"
        else:
            msg = "图片 API 待接入，已生成请求参数与占位图位"
        _stage(
            job_id,
            "images",
            status="done",
            percent=100,
            message=msg,
            output=_image_output(variants),
        )

        artifact = _artifact(extracted, variants)
        _finish(job_id, artifact)
    except Exception as exc:
        _fail(job_id, str(exc))
        # 失败也要留痕：存一条带「运行诊断」的记录，方便事后翻出来看是哪一步、报什么错。
        try:
            created_at = get_job(job_id).get("created_at") if get_job(job_id) else None
            history_store.save(
                job_id,
                _failure_artifact(current_step, str(exc), extracted),
                created_at=created_at,
            )
        except Exception:  # noqa: BLE001 - 记录失败诊断不应再抛错
            pass


def _extract(
    url: Optional[str],
    edited_extracted: Optional[ExtractedPost],
    platform_hint: Optional[str],
    source_type: Optional[str],
) -> ExtractedPost:
    if edited_extracted is not None:
        update: Dict[str, Any] = {}
        if url and not edited_extracted.source_url:
            update["source_url"] = url
        if edited_extracted.needs_manual and (edited_extracted.title or edited_extracted.body):
            update["needs_manual"] = False
        extracted = edited_extracted.model_copy(update=update)
        return extraction_service.augment_with_video_analysis(
            extracted,
            source_url=url or extracted.source_url,
            platform=platform_hint or extracted.platform,
            source_type=source_type,
        )

    if not url:
        raise RuntimeError("请先粘贴链接，或填写左下角提取信息。")

    if config.N8N_EXTRACT_WEBHOOK_URL:
        try:
            data = _post_json(
                config.N8N_EXTRACT_WEBHOOK_URL,
                {"url": url, "platform": platform_hint, "source_type": source_type},
            )
            extracted_data = data.get("extracted") if isinstance(data, dict) else data
            if isinstance(extracted_data, dict):
                extracted = ExtractedPost(**extracted_data)
                return extraction_service.augment_with_video_analysis(
                    extracted,
                    source_url=url,
                    platform=platform_hint or extracted.platform,
                    source_type=source_type,
                )
        except Exception:
            # TikHub/local scraper remains the fallback so the app still works while n8n is being wired.
            pass
    return extraction_service.extract_from_url(
        url,
        platform_hint=platform_hint,
        source_type=source_type,
    )


def _variant_options(options: Optional[GenerateOptions], index: int, total: int) -> GenerateOptions:
    base = options or GenerateOptions()
    return base.model_copy(update={"variant_index": index, "variant_total": total})


def _generate_variants_with_images(
    job_id: str,
    extracted: ExtractedPost,
    options: Optional[GenerateOptions],
    provider: Optional[str],
    variant_count: int,
) -> List[Dict[str, Any]]:
    progress_lock = threading.Lock()
    rewrite_done = 0
    images_done = 0

    _stage(
        job_id,
        "rewrite",
        status="running",
        percent=5,
        message=f"正在并行裂变 {variant_count} 条内容…",
    )
    _stage(
        job_id,
        "images",
        status="running",
        percent=0,
        message="图片生成会在单条文案完成后立即并行接力…",
        activate=False,
    )

    def mark_rewrite_done(index: int) -> None:
        nonlocal rewrite_done
        with progress_lock:
            rewrite_done += 1
            done = rewrite_done
        _stage(
            job_id,
            "rewrite",
            status="running",
            percent=int(done / variant_count * 100),
            message=f"第 {index}/{variant_count} 条文案完成，正在接力生成图片…",
        )

    def mark_images_done(index: int) -> None:
        nonlocal images_done
        with progress_lock:
            images_done += 1
            done = images_done
            rewrites_complete = rewrite_done >= variant_count
        _stage(
            job_id,
            "images",
            status="running",
            percent=max(5, int(done / variant_count * 100)),
            message=f"第 {index}/{variant_count} 条图片生成完成",
            activate=rewrites_complete,
        )

    variants: List[Dict[str, Any]] = []
    worker_count = min(variant_count, _MAX_PARALLEL_VARIANTS)
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = {
            executor.submit(
                _generate_variant_with_images,
                index,
                variant_count,
                extracted,
                options,
                provider,
                mark_rewrite_done,
                mark_images_done,
            ): index
            for index in range(1, variant_count + 1)
        }
        for future in as_completed(futures):
            variants.append(future.result())

    return sorted(variants, key=lambda item: item.get("index") or 0)


def _generate_variant_with_images(
    index: int,
    variant_count: int,
    extracted: ExtractedPost,
    options: Optional[GenerateOptions],
    provider: Optional[str],
    on_rewrite_done: Callable[[int], None],
    on_images_done: Callable[[int], None],
) -> Dict[str, Any]:
    generated, used_provider, fallback_note = _rewrite(
        extracted,
        _variant_options(options, index, variant_count),
        provider,
    )
    on_rewrite_done(index)

    image_bundle = image_service.generate_images(
        generated,
        extracted,
        count=_resolve_image_count(options, extracted),
        extra_prompt=options.extra_prompt if options else None,
        image_mode=options.image_mode if options else None,
    )
    on_images_done(index)

    return {
        "index": index,
        "provider": used_provider,
        "fallback": fallback_note,
        "copy": generated.model_dump(),
        "images": image_bundle.get("images") or [],
        "image_request": image_bundle.get("request"),
        "image_mode": image_bundle.get("mode"),
        "image_api_ready": image_bundle.get("api_ready"),
        "image_error": image_bundle.get("error"),
    }


def _resolve_image_count(options: Optional[GenerateOptions], extracted: ExtractedPost) -> int:
    """决定每条生成多少张配图：优先用用户设置，否则默认与原链接图片数量一致。"""
    requested = getattr(options, "image_count", None) if options else None
    if requested is None:
        requested = len(extracted.images or []) or 4
    return max(1, min(10, int(requested)))


def _rewrite(
    extracted: ExtractedPost,
    options: Optional[GenerateOptions],
    provider: Optional[str],
) -> tuple[GeneratedPost, str, Optional[str]]:
    primary = (provider or config.LLM_PROVIDER or ("n8n" if config.N8N_REWRITE_WEBHOOK_URL else "deepseek")).lower()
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
    activate: bool = True,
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
        if activate:
            job["current_stage"] = stage_id
            job["message"] = message
        job["percent"] = _overall_percent(job["stages"])


def _finish(job_id: str, artifact: Dict[str, Any]) -> None:
    with _LOCK:
        job = PIPELINE_JOBS.get(job_id)
        if not job:
            return
        created_at = job.get("created_at")
        job.update({
            "status": "done",
            "percent": 100,
            "current_stage": "done",
            "message": "成品已整合完成",
            "artifact": artifact,
        })
    # 落盘到历史记录（放在锁外，且失败不影响主流程）。
    try:
        history_store.save(job_id, artifact, created_at=created_at)
    except Exception:  # noqa: BLE001 - 历史保存是附加能力，绝不应阻断生成结果
        pass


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


def _extract_output(extracted: ExtractedPost, source: str) -> Dict[str, Any]:
    metrics = extracted.metrics.model_dump() if extracted.metrics else {}
    raw = extracted.raw or {}
    return {
        "source": source,
        "platform": extracted.platform,
        "title": extracted.title,
        "body_preview": extracted.body[:120],
        "tags": extracted.tags,
        "images_count": len(extracted.images or []),
        "has_video": bool(extracted.video),
        "video_transcription_status": raw.get("video_transcription_status"),
        "video_analysis_status": raw.get("video_analysis_status"),
        "author": extracted.author.name if extracted.author else None,
        "metrics": metrics,
    }


def _rewrite_output(variants: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "count": len(variants),
        "titles": [v.get("copy", {}).get("title", "") for v in variants[:5]],
        "fallbacks": [v.get("fallback") for v in variants if v.get("fallback")],
    }


def _image_output(variants: List[Dict[str, Any]]) -> Dict[str, Any]:
    errors = [v.get("image_error") for v in variants if v.get("image_error")]
    image_items = [
        img
        for variant in variants
        for img in (variant.get("images") or [])
        if isinstance(img, dict)
    ]
    usable_count = sum(1 for img in image_items if img.get("url"))
    return {
        "count": usable_count,
        "placeholder_count": len(image_items) - usable_count,
        "variant_count": len(variants),
        "api_ready": any(v.get("image_api_ready") for v in variants),
        "error": "；".join(errors) if errors else None,
    }


def _artifact(extracted: ExtractedPost, variants: List[Dict[str, Any]]) -> Dict[str, Any]:
    artifact_variants = []
    for variant in variants:
        copy_data = variant.get("copy") or {}
        tags = " ".join(f"#{tag}" for tag in copy_data.get("tags", []))
        final_text = f"{copy_data.get('title', '')}\n\n{copy_data.get('body', '')}\n\n{tags}".strip()
        artifact_variants.append({
            "index": variant.get("index"),
            "provider": variant.get("provider"),
            "fallback": variant.get("fallback"),
            "copy": copy_data,
            "images": variant.get("images") or [],
            "image_request": variant.get("image_request"),
            "image_mode": variant.get("image_mode"),
            "image_api_ready": variant.get("image_api_ready"),
            "image_error": variant.get("image_error"),
            "final_text": final_text,
        })

    primary = artifact_variants[0] if artifact_variants else {}
    return {
        "provider": primary.get("provider"),
        "fallback": primary.get("fallback"),
        "extracted": extracted.model_dump(),
        "copy": primary.get("copy") or {},
        "images": primary.get("images") or [],
        "image_request": primary.get("image_request"),
        "image_mode": primary.get("image_mode"),
        "image_api_ready": primary.get("image_api_ready"),
        "image_error": primary.get("image_error"),
        "final_text": primary.get("final_text") or "",
        "variant_count": len(artifact_variants),
        "variants": artifact_variants,
        "diagnostics": _build_diagnostics(extracted, artifact_variants),
    }


def _build_diagnostics(extracted: ExtractedPost, variants: List[Dict[str, Any]]) -> Dict[str, Any]:
    """把每一步的状态 + 真实报错汇总成「运行诊断」，供前端红/绿展示、事后排查。

    status 取值：ok（成功）| warn（部分成功/有回退）| error（整步失败）。
    """
    # ① 抓取/读取
    img_count = len(extracted.images or [])
    extract_detail = f"{extracted.platform or '未知'} · 原图 {img_count} 张"
    if extracted.video:
        extract_detail += " · 含视频"
    extract_step = {"id": "extract", "name": "抓取 / 读取", "status": "ok", "detail": extract_detail, "errors": []}

    # ② 文案裂变
    providers = [p for p in {v.get("provider") for v in variants} if p]
    fallbacks = [v.get("fallback") for v in variants if v.get("fallback")]
    rewrite_step = {
        "id": "rewrite",
        "name": "文案裂变",
        "status": "warn" if fallbacks else "ok",
        "detail": f"{' / '.join(providers) or '—'} · {len(variants)} 条" + ("（有回退）" if fallbacks else ""),
        "errors": fallbacks,
    }

    # ③ 配图生成
    all_imgs = [img for v in variants for img in (v.get("images") or []) if isinstance(img, dict)]
    ok_count = sum(1 for img in all_imgs if img.get("url"))
    total = len(all_imgs)
    img_errors: List[str] = []
    for v in variants:
        for img in (v.get("images") or []):
            if isinstance(img, dict) and not img.get("url") and img.get("error"):
                img_errors.append(f"第{v.get('index')}条 {img.get('caption') or ''}：{img.get('error')}")
        if v.get("image_error"):
            img_errors.append(f"第{v.get('index')}条：{v.get('image_error')}")
    if total == 0:
        img_status = "warn"
    elif ok_count == 0:
        img_status = "error"
    elif ok_count < total:
        img_status = "warn"
    else:
        img_status = "ok"
    images_step = {
        "id": "images",
        "name": "配图生成",
        "status": img_status,
        "detail": f"成功 {ok_count}/{total} 张" if total else "无配图",
        "errors": img_errors[:12],
    }

    steps = [extract_step, rewrite_step, images_step]
    overall = "error" if any(s["status"] == "error" for s in steps) else (
        "warn" if any(s["status"] == "warn" for s in steps) else "ok"
    )
    return {"overall": overall, "steps": steps}


def _failure_artifact(failed_step: str, message: str, extracted: Optional[ExtractedPost]) -> Dict[str, Any]:
    """生成失败时的最小成品：只带「运行诊断」，标出是哪一步、报什么错。"""
    step_names = {"extract": "抓取 / 读取", "rewrite": "文案裂变", "images": "配图生成"}
    order = ["extract", "rewrite", "images"]
    steps = []
    reached_fail = False
    for sid in order:
        if sid == failed_step:
            steps.append({"id": sid, "name": step_names[sid], "status": "error", "detail": "失败", "errors": [message]})
            reached_fail = True
        elif not reached_fail:
            steps.append({"id": sid, "name": step_names[sid], "status": "ok", "detail": "已完成", "errors": []})
        else:
            steps.append({"id": sid, "name": step_names[sid], "status": "skip", "detail": "未执行", "errors": []})
    ex_dump = extracted.model_dump() if extracted else {}
    return {
        "provider": None,
        "extracted": ex_dump,
        "copy": {"title": (ex_dump.get("title") or "生成失败")},
        "images": [],
        "final_text": "",
        "variant_count": 0,
        "variants": [],
        "status": "error",
        "error": message,
        "diagnostics": {"overall": "error", "steps": steps},
    }


def _copy_job(job: Dict[str, Any]) -> Dict[str, Any]:
    return copy.deepcopy(job)


def _artifact_has_image_url(artifact: Any, url: str) -> bool:
    if not isinstance(artifact, dict):
        return False

    image_items: List[Dict[str, Any]] = []
    image_items.extend([img for img in (artifact.get("images") or []) if isinstance(img, dict)])
    for variant in artifact.get("variants") or []:
        if isinstance(variant, dict):
            image_items.extend([img for img in (variant.get("images") or []) if isinstance(img, dict)])

    return any((img.get("url") or "").strip() == url for img in image_items)
