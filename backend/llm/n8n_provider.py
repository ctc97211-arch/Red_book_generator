"""n8n 提供方：把生成交给 n8n 的 webhook 工作流执行。

FastAPI 仍从 Skill（单一真源）构建 system + user，再 POST 给 n8n；
n8n 工作流里用 DeepSeek 创作并返回结构化 JSON（GeneratedPost 形状）。
"""
from typing import Any, Dict, Optional

from backend import config
from backend.llm.base import LLMProvider


class N8nProvider(LLMProvider):
    name = "n8n"

    def __init__(self) -> None:
        url = config.N8N_REWRITE_WEBHOOK_URL or config.N8N_WEBHOOK_URL
        if not url:
            raise RuntimeError(
                "未配置 N8N_REWRITE_WEBHOOK_URL / N8N_WEBHOOK_URL：请在 .env 填入 n8n 文案工作流的 Production webhook URL。"
            )
        self.url = url
        self.timeout = config.N8N_TIMEOUT

    def generate(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = True,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        import httpx  # 延迟导入

        ctx = context or {}
        options = ctx.get("_generation_options") or {}
        extracted = ctx.get("extracted") if isinstance(ctx.get("extracted"), dict) else {
            k: v for k, v in ctx.items() if not k.startswith("_")
        }
        workflow = ctx.get("_prompt_task") or "post_rewrite"
        payload = {
            # Backward-compatible fields for the existing n8n workflow.
            "system": system,
            "user": user,
            "platform": ctx.get("platform", "xiaohongshu"),
            # Current pipeline fields. Newer n8n workflows can read these
            # directly instead of re-parsing the prompt text.
            "workflow": workflow,
            "workflow_version": "2026-07-01-pipeline-v2",
            "json_mode": json_mode,
            "extracted": extracted,
            "options": options,
            "style_preset": ctx.get("style_preset"),
            "style_label": ctx.get("style_label"),
            "target_content_type": options.get("content_type") or ctx.get("platform", "unknown"),
        }
        resp = httpx.post(self.url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict):
            raise ValueError("n8n 返回的不是 JSON 对象")
        return data
