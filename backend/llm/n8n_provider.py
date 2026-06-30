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

        payload = {
            "system": system,
            "user": user,
            "platform": (context or {}).get("platform", "xiaohongshu"),
        }
        resp = httpx.post(self.url, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict):
            raise ValueError("n8n 返回的不是 JSON 对象")
        return data
