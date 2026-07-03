"""图片生成接口预留层。

当前没有接入真实图片模型时，返回 2-4 个待生成图片位和明确 prompt。
接入方式：
- 配 N8N_IMAGE_WEBHOOK_URL：让 n8n 负责图片生成工作流。
- 或配 IMAGE_GENERATION_API_URL：直接把 prompts 发给图片模型 API。
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
from typing import Any, Callable, Dict, List, Optional

from backend import config
from backend.models import ExtractedPost, GeneratedPost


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
    return deduped[:count]


def generate_images(
    generated: GeneratedPost,
    extracted: ExtractedPost,
    count: int = 4,
    extra_prompt: Optional[str] = None,
) -> Dict[str, Any]:
    display_prompts = build_image_prompts(generated, extracted, count=count)
    api_prompts = _apply_extra_prompt(display_prompts, extra_prompt)
    payload = {
        "platform": generated.platform or extracted.platform,
        "title": generated.title,
        "body": generated.body,
        "tags": generated.tags,
        "prompts": api_prompts,
        "count": len(api_prompts),
        "size": "1024x1365",
        "aspect_ratio": "3:4",
        "source_url": extracted.source_url,
        "source_images": extracted.images,
    }
    public_request = {
        **payload,
        "prompts": display_prompts,
        "extra_prompt_applied": bool(extra_prompt),
    }

    endpoint = config.N8N_IMAGE_WEBHOOK_URL or config.IMAGE_GENERATION_API_URL
    if endpoint:
        try:
            return {
                "mode": "api",
                "api_ready": True,
                "images": _call_image_api(endpoint, payload, api_prompts, display_prompts),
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


def _call_image_api(
    endpoint: str,
    payload: Dict[str, Any],
    prompts: List[str],
    display_prompts: List[str],
) -> List[Dict[str, Any]]:
    import httpx

    headers = {"User-Agent": "post-clone/1.0"}
    if config.IMAGE_GENERATION_API_KEY:
        headers["Authorization"] = f"Bearer {config.IMAGE_GENERATION_API_KEY}"

    if _is_openai_compatible_image_endpoint(endpoint):
        return _call_openai_compatible_image_api(endpoint, headers, prompts, display_prompts)
    if _is_ark_image_endpoint(endpoint):
        return _call_ark_seedream_image_api(endpoint, headers, prompts, display_prompts)

    resp = httpx.post(endpoint, json=payload, headers=headers, timeout=config.IMAGE_GENERATION_TIMEOUT)
    _raise_for_status(resp)
    data = resp.json()
    return _normalize_images(data, display_prompts)


def _is_openai_compatible_image_endpoint(endpoint: str) -> bool:
    clean = endpoint.lower().rstrip("/")
    return clean.endswith("/v1/images/generations")


def _is_zexapi_image_endpoint(endpoint: str) -> bool:
    clean = endpoint.lower().rstrip("/")
    return "zexapi.com" in clean and clean.endswith("/v1/images/generations")


def _is_ark_image_endpoint(endpoint: str) -> bool:
    clean = endpoint.lower().rstrip("/")
    return "volces.com" in clean and clean.endswith("/api/v3/images/generations")


def _call_openai_compatible_image_api(
    endpoint: str,
    headers: Dict[str, str],
    prompts: List[str],
    display_prompts: List[str],
) -> List[Dict[str, Any]]:
    import httpx

    if not config.IMAGE_GENERATION_API_KEY:
        raise RuntimeError("缺少 IMAGE_GENERATION_API_KEY，无法调用图片生成接口。")

    is_zexapi = _is_zexapi_image_endpoint(endpoint)

    def request_one(idx: int, prompt: str) -> Dict[str, Any]:
        display_prompt = display_prompts[idx] if idx < len(display_prompts) else prompt
        api_prompt = _prepare_image_prompt(prompt)
        request_body = {
            "model": config.IMAGE_GENERATION_MODEL,
            "prompt": api_prompt,
            "size": config.IMAGE_GENERATION_SIZE,
        }
        if not is_zexapi:
            request_body["n"] = 1
        if config.IMAGE_GENERATION_QUALITY:
            request_body["quality"] = config.IMAGE_GENERATION_QUALITY

        resp = httpx.post(endpoint, json=request_body, headers=headers, timeout=config.IMAGE_GENERATION_TIMEOUT)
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
                "quality": config.IMAGE_GENERATION_QUALITY or None,
                "provider": "zexapi-image2" if is_zexapi else "openai-compatible",
                "usage": data.get("usage") if isinstance(data, dict) else None,
            },
        }

    return _run_image_prompt_requests(prompts, display_prompts, request_one)


def _call_ark_seedream_image_api(
    endpoint: str,
    headers: Dict[str, str],
    prompts: List[str],
    display_prompts: List[str],
) -> List[Dict[str, Any]]:
    import httpx

    if not config.IMAGE_GENERATION_API_KEY:
        raise RuntimeError("缺少 IMAGE_GENERATION_API_KEY，无法调用 Seedream 图片接口。")

    def request_one(idx: int, prompt: str) -> Dict[str, Any]:
        display_prompt = display_prompts[idx] if idx < len(display_prompts) else prompt
        api_prompt = _prepare_image_prompt(prompt)
        request_body = {
            "model": config.IMAGE_GENERATION_MODEL,
            "prompt": api_prompt,
            "sequential_image_generation": "disabled",
            "response_format": "url",
            "size": config.IMAGE_GENERATION_SIZE,
            "stream": False,
            "watermark": True,
        }
        resp = httpx.post(endpoint, json=request_body, headers=headers, timeout=config.IMAGE_GENERATION_TIMEOUT)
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
                "provider": "volcengine-ark-seedream",
                "raw": item,
            },
        }

    return _run_image_prompt_requests(prompts, display_prompts, request_one)


def _run_image_prompt_requests(
    prompts: List[str],
    display_prompts: List[str],
    request_one: Callable[[int, str], Dict[str, Any]],
) -> List[Dict[str, Any]]:
    prompt_items = list(enumerate(prompts[:4]))
    if not prompt_items:
        return _pending_images(display_prompts)

    images: List[Optional[Dict[str, Any]]] = [None] * len(prompt_items)
    with ThreadPoolExecutor(max_workers=min(len(prompt_items), 4)) as executor:
        futures = {
            executor.submit(request_one, idx, prompt): idx
            for idx, prompt in prompt_items
        }
        for future in as_completed(futures):
            idx = futures[future]
            images[idx] = future.result()

    return [image for image in images if image] or _pending_images(display_prompts)


def _prepare_image_prompt(prompt: str) -> str:
    clean = " ".join(str(prompt).split())
    if _needs_prompt_abstraction(clean):
        return (
            "原创竖版社媒封面海报：一名虚构足球运动员在大型体育场灯光下庆祝进球，"
            "画面动感、有冲击力，蓝白红运动配色，电影感摄影，真实体育新闻海报风格，"
            "不使用任何真实球员肖像，不出现真实球队队徽、赛事标识、品牌 logo 或可识别文字，"
            "不模仿具体摄影作品，保留标题留白区域，适合小红书封面。"
        )
    return (
        f"{clean}。要求：原创画面，不使用真实人物肖像、真实品牌 logo、赛事标识或版权角色，"
        "不出现可识别文字。"
    )


def _needs_prompt_abstraction(prompt: str) -> bool:
    sensitive_terms = (
        "姆巴佩", "罗纳尔多", "大罗", "梅西", "C罗", "内马尔", "哈兰德",
        "世界杯", "FIFA", "欧冠", "NBA", "科比", "詹姆斯",
        "法国队", "瑞典队", "阿根廷队", "葡萄牙队", "巴西队",
    )
    lowered = prompt.lower()
    return any(term.lower() in lowered for term in sensitive_terms)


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


def _normalize_images(data: Any, prompts: List[str]) -> List[Dict[str, Any]]:
    raw_images = data.get("images") if isinstance(data, dict) else data
    if isinstance(raw_images, dict):
        raw_images = raw_images.get("data") or raw_images.get("items") or []
    if not isinstance(raw_images, list):
        raw_images = []

    images: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_images[:4]):
        prompt = prompts[idx] if idx < len(prompts) else ""
        if isinstance(item, str):
            url = item
            meta: Dict[str, Any] = {}
        elif isinstance(item, dict):
            url = (
                item.get("url")
                or item.get("image_url")
                or item.get("output_url")
                or item.get("b64_json")
                or item.get("base64")
            )
            meta = item
        else:
            url = None
            meta = {}
        images.append({
            "id": f"img-{idx + 1}",
            "status": "done" if url else "pending_api",
            "url": url,
            "prompt": prompt,
            "caption": f"图 {idx + 1}",
            "meta": meta,
        })

    if images:
        return images
    return _pending_images(prompts)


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
