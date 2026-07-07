"""图片生成接口层。

未配置真实图片模型时，返回 2-4 个待生成图片位和明确 prompt。
图片高仿走 /v1/images/generations，图片复刻走 /v1/images/edits：
{"model": "...", "prompt": "...", "size": "...", "image": "...或[...]"}。
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import time
from typing import Any, Callable, Dict, List, Optional

from backend import config
from backend.models import ExtractedPost, GeneratedPost

IMAGE_MODE_HIGH_FIDELITY = "high_fidelity"
IMAGE_MODE_REPLICATE = "replicate"


def build_image_prompts(generated: GeneratedPost, extracted: ExtractedPost, count: int = 4) -> List[str]:
    prompts: List[str] = []
    if generated.cover_suggestion:
        prompts.append(generated.cover_suggestion)
    prompts.extend(generated.image_prompts or [])

    title = generated.title or extracted.title or "社交平台图文封面"
    tags = "、".join(generated.tags[:4] or extracted.tags[:4])
    fallback_scenes = [
        f"竖版首图，主题《{title}》，画面干净、有真实生活感，适合小红书封面，保留可放大字标题的留白。",
        f"细节图，围绕「{tags or title}」做近景构图，光线自然，适合图文第二张。",
        f"场景图，展示使用前后或步骤过程，竖版 3:4，画面有层次但不过度花哨。",
        f"总结图，适合放清单或要点，背景简洁，整体风格和封面一致。",
    ]
    prompts.extend(fallback_scenes)

    deduped: List[str] = []
    for prompt in prompts:
        clean = " ".join(str(prompt).split())
        if clean and clean not in deduped:
            deduped.append(clean)
        if len(deduped) >= count:
            break

    # 用户要求的张数可能超过已有提示词数量，补足编号补充图，保证按需出图。
    supplement_index = 1
    while len(deduped) < count:
        deduped.append(
            f"补充图 {supplement_index}，围绕《{title}》延展一个新的画面视角，竖版 3:4，"
            f"风格与封面统一，画面干净有真实感。"
        )
        supplement_index += 1
    return deduped[:count]


def generate_images(
    generated: GeneratedPost,
    extracted: ExtractedPost,
    count: int = 4,
    extra_prompt: Optional[str] = None,
    image_mode: Optional[str] = None,
) -> Dict[str, Any]:
    mode = _normalize_image_mode(image_mode)
    display_prompts = build_image_prompts(generated, extracted, count=count)
    api_prompts = _apply_extra_prompt(display_prompts, extra_prompt)
    reference_images = _reference_image_urls(extracted)
    endpoint = _image_endpoint_for_mode(mode)
    payload = {
        "endpoint": endpoint,
        "image_mode": mode,
        "model": config.IMAGE_GENERATION_MODEL,
        "size": config.IMAGE_GENERATION_SIZE,
        "prompts": api_prompts,
        "count": len(api_prompts),
        "platform": generated.platform or extracted.platform,
        "title": generated.title,
        "body": generated.body,
        "tags": generated.tags,
        "source_url": extracted.source_url,
    }
    if mode == IMAGE_MODE_REPLICATE and reference_images:
        payload["image"] = _image_request_value(reference_images)
    public_request = {
        **payload,
        "prompts": display_prompts,
        "extra_prompt_applied": bool(extra_prompt),
    }

    if image_mode == IMAGE_MODE_REPLICATE and not endpoint:
        return {
            "mode": "api_fallback",
            "api_ready": False,
            "error": "缺少 IMAGE_EDIT_API_URL，无法调用图片复刻接口。",
            "images": _pending_images(display_prompts),
            "request": public_request,
        }

    if endpoint:
        try:
            return {
                "mode": "api",
                "api_ready": True,
                "images": _call_image_api(endpoint, api_prompts, display_prompts, reference_images, mode),
                "request": public_request,
            }
        except Exception as exc:
            return {
                "mode": "api_fallback",
                "api_ready": False,
                "error": str(exc),
                "images": _pending_images(display_prompts),
                "request": public_request,
            }

    return {
        "mode": "pending_api",
        "api_ready": False,
        "images": _pending_images(display_prompts),
        "request": public_request,
    }


def _apply_extra_prompt(prompts: List[str], extra_prompt: Optional[str]) -> List[str]:
    clean_extra = " ".join(str(extra_prompt or "").split())
    if not clean_extra:
        return prompts
    return [f"{prompt}\n\n额外风格要求：{clean_extra}" for prompt in prompts]


def _normalize_image_mode(image_mode: Optional[str]) -> str:
    mode = str(image_mode or "").strip().lower()
    if mode in {"replicate", "copy", "image_to_image", "edit", "edits", "复刻", "图生图"}:
        return IMAGE_MODE_REPLICATE
    return IMAGE_MODE_HIGH_FIDELITY


def _image_endpoint_for_mode(image_mode: str) -> str:
    if image_mode == IMAGE_MODE_REPLICATE:
        return config.IMAGE_EDIT_API_URL
    return config.IMAGE_GENERATION_API_URL


def _reference_image_urls(extracted: ExtractedPost) -> List[str]:
    candidates = list(extracted.images or [])
    if extracted.video and extracted.video.cover:
        candidates.append(extracted.video.cover)

    urls: List[str] = []
    for value in candidates:
        clean = str(value or "").strip()
        if not clean.startswith(("http://", "https://")):
            continue
        if clean not in urls:
            urls.append(clean)
        if len(urls) >= 8:
            break
    return urls


def _image_request_value(reference_images: List[str]) -> Any:
    if len(reference_images) == 1:
        return reference_images[0]
    return reference_images


def _call_image_api(
    endpoint: str,
    prompts: List[str],
    display_prompts: List[str],
    reference_images: List[str],
    image_mode: str,
) -> List[Dict[str, Any]]:
    if not config.IMAGE_GENERATION_API_KEY:
        raise RuntimeError("缺少 IMAGE_GENERATION_API_KEY，无法调用图片生成接口。")
    if image_mode == IMAGE_MODE_REPLICATE and not reference_images:
        raise RuntimeError("图片复刻需要提取到至少一张原图链接，请先提取带图片的内容或补充图片链接。")

    headers = {
        "Authorization": f"Bearer {config.IMAGE_GENERATION_API_KEY}",
        "Content-Type": "application/json",
        "User-Agent": "post-clone/1.0",
    }

    def request_one(idx: int, prompt: str) -> Dict[str, Any]:
        import httpx

        display_prompt = display_prompts[idx] if idx < len(display_prompts) else prompt
        api_prompt = _prepare_image_prompt(prompt, image_mode)
        request_body = {
            "model": config.IMAGE_GENERATION_MODEL,
            "prompt": api_prompt,
            "size": config.IMAGE_GENERATION_SIZE,
        }
        if image_mode == IMAGE_MODE_REPLICATE:
            request_body["image"] = _image_request_value(reference_images)

        resp = _post_image_with_retry(endpoint, request_body, headers)
        _raise_for_status(resp)
        data = resp.json()
        item = ((data.get("data") or [{}])[0]) if isinstance(data, dict) else {}
        url = _image_url_from_item(item)

        return {
            "id": f"img-{idx + 1}",
            "status": "done" if url else "pending_api",
            "url": url,
            "prompt": display_prompt,
            "caption": f"图 {idx + 1}",
            "meta": {
                "model": config.IMAGE_GENERATION_MODEL,
                "size": config.IMAGE_GENERATION_SIZE,
                "provider": "image2-edits" if image_mode == IMAGE_MODE_REPLICATE else "image2-generations",
                "image_mode": image_mode,
                "reference_images_count": len(reference_images),
                "usage": data.get("usage") if isinstance(data, dict) else None,
            },
        }

    return _run_image_prompt_requests(prompts, display_prompts, request_one)


def _post_image_with_retry(endpoint: str, request_body: Dict[str, Any], headers: Dict[str, str]) -> Any:
    """调用图片 API，对「服务端断连/不完整响应/超时」这类临时错误做几次重试。

    zexapi image2 在高并发或高负载时经常掐断连接（RemoteProtocolError），
    重试通常就能拿到结果，比直接判失败体验好很多。
    """
    import httpx

    transient = (
        httpx.RemoteProtocolError,  # Server disconnected / incomplete chunked read
        httpx.ReadError,
        httpx.ReadTimeout,
        httpx.ConnectError,
        httpx.ConnectTimeout,
        httpx.WriteError,
    )
    attempts = config.IMAGE_GENERATION_RETRIES + 1
    last_exc: Optional[Exception] = None
    for attempt in range(attempts):
        try:
            return httpx.post(
                endpoint,
                json=request_body,
                headers=headers,
                timeout=config.IMAGE_GENERATION_TIMEOUT,
            )
        except transient as exc:
            last_exc = exc
            if attempt < attempts - 1:
                time.sleep(1.5 * (attempt + 1))  # 逐次退避，给服务端喘口气
    raise last_exc  # type: ignore[misc]


def _run_image_prompt_requests(
    prompts: List[str],
    display_prompts: List[str],
    request_one: Callable[[int, str], Dict[str, Any]],
) -> List[Dict[str, Any]]:
    prompt_items = list(enumerate(prompts[:4]))
    if not prompt_items:
        return _pending_images(display_prompts)

    workers = max(1, min(len(prompt_items), config.IMAGE_GENERATION_CONCURRENCY))
    images: List[Optional[Dict[str, Any]]] = [None] * len(prompt_items)
    errors: List[str] = []
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(request_one, idx, prompt): idx
            for idx, prompt in prompt_items
        }
        for future in as_completed(futures):
            idx = futures[future]
            try:
                images[idx] = future.result()
            except Exception as exc:
                # 单张失败（如某个提示词被版权风控拒、超时）不应拖垮整批，
                # 只把这一张标记为失败占位，其余成功的图照常返回。
                errors.append(str(exc))
                images[idx] = _failed_image(idx, display_prompts, str(exc))

    results = [image for image in images if image]
    # 只有当四张全部失败、一张可用图都没有时，才把错误抛给上层显示整体失败横幅。
    if errors and not any(image.get("url") for image in results):
        raise RuntimeError(errors[0])
    return results or _pending_images(display_prompts)


def _failed_image(idx: int, display_prompts: List[str], message: str) -> Dict[str, Any]:
    prompt = display_prompts[idx] if idx < len(display_prompts) else ""
    return {
        "id": f"img-{idx + 1}",
        "status": "error",
        "url": None,
        "prompt": prompt,
        "caption": f"图 {idx + 1}",
        "error": message,
        "meta": None,
    }


def _prepare_image_prompt(prompt: str, image_mode: str) -> str:
    clean = " ".join(str(prompt).split())
    if image_mode == IMAGE_MODE_REPLICATE:
        return (
            f"{clean}。请以参考图为准进行图生图复刻：严格保留原图里的主体、实物、空间结构、"
            "材质、颜色、数量和相对位置，不新增、不删除、不替换任何核心物体；"
            "只允许调整拍摄角度、镜头焦段、构图、光线、滤镜和整体质感。"
            "适合房地产中介或商品展示的明亮、干净、真实质感，不出现可识别文字、水印或新 logo。"
        )
    # 图片高仿沿用启用高仿/复刻功能之前的通用提示词：直接把场景提示词发给图片 API，
    # 不再套用「虚构运动员海报」这类抽象改写，避免生成海报式画面。
    return clean


def _image_url_from_item(item: Any) -> Optional[str]:
    if isinstance(item, str):
        return item
    if not isinstance(item, dict):
        return None
    value = (
        item.get("url")
        or item.get("image_url")
        or item.get("output_url")
        or item.get("b64_json")
        or item.get("base64")
    )
    if isinstance(value, str) and value and not value.startswith(("http://", "https://", "data:")):
        return f"data:image/png;base64,{value}"
    return value


def _raise_for_status(resp: Any) -> None:
    if 200 <= resp.status_code < 300:
        return

    message = resp.text
    try:
        data = resp.json()
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict) and error.get("message"):
                message = str(error["message"])
    except Exception:
        pass

    message = re.sub(r"sk-[A-Za-z0-9_*\\-]+", "[redacted-api-key]", message)
    message = re.sub(r"ark-[A-Za-z0-9_*\\-]+", "[redacted-api-key]", message)
    raise RuntimeError(f"图片 API 请求失败（HTTP {resp.status_code}）：{message}")


def _pending_images(prompts: List[str]) -> List[Dict[str, Optional[str]]]:
    return [
        {
            "id": f"img-{idx + 1}",
            "status": "pending_api",
            "url": None,
            "prompt": prompt,
            "caption": f"图 {idx + 1}",
            "meta": None,
        }
        for idx, prompt in enumerate(prompts[:4])
    ]
