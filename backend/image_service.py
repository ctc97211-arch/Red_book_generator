"""图片生成接口预留层。

当前没有接入真实图片模型时，返回 2-4 个待生成图片位和明确 prompt。
接入方式：
- 配 N8N_IMAGE_WEBHOOK_URL：让 n8n 负责图片生成工作流。
- 或配 IMAGE_GENERATION_API_URL：直接把 prompts 发给图片模型 API。
"""
from typing import Any, Dict, List, Optional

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


def generate_images(generated: GeneratedPost, extracted: ExtractedPost, count: int = 4) -> Dict[str, Any]:
    prompts = build_image_prompts(generated, extracted, count=count)
    payload = {
        "platform": generated.platform or extracted.platform,
        "title": generated.title,
        "body": generated.body,
        "tags": generated.tags,
        "prompts": prompts,
        "count": len(prompts),
        "size": "1024x1365",
        "aspect_ratio": "3:4",
        "source_url": extracted.source_url,
        "source_images": extracted.images,
    }

    endpoint = config.N8N_IMAGE_WEBHOOK_URL or config.IMAGE_GENERATION_API_URL
    if endpoint:
        try:
            return {
                "mode": "api",
                "api_ready": True,
                "images": _call_image_api(endpoint, payload, prompts),
                "request": payload,
            }
        except Exception as exc:
            return {
                "mode": "api_fallback",
                "api_ready": True,
                "error": str(exc),
                "images": _pending_images(prompts),
                "request": payload,
            }

    return {
        "mode": "pending_api",
        "api_ready": False,
        "images": _pending_images(prompts),
        "request": payload,
    }


def _call_image_api(endpoint: str, payload: Dict[str, Any], prompts: List[str]) -> List[Dict[str, Any]]:
    import httpx

    headers = {"User-Agent": "post-clone/1.0"}
    if config.IMAGE_GENERATION_API_KEY:
        headers["Authorization"] = f"Bearer {config.IMAGE_GENERATION_API_KEY}"

    resp = httpx.post(endpoint, json=payload, headers=headers, timeout=config.IMAGE_GENERATION_TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    return _normalize_images(data, prompts)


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
            prompt = item.get("prompt") or prompt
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
