"""DeepSeek 提供方（OpenAI 兼容协议）。"""
from typing import Any, Dict, Optional

from backend import config
from backend.llm.base import LLMProvider, loads_lenient


class DeepSeekProvider(LLMProvider):
    name = "deepseek"

    def __init__(self) -> None:
        if not config.DEEPSEEK_API_KEY:
            raise RuntimeError(
                "缺少 DEEPSEEK_API_KEY：请在 .env 配置，或把 LLM_PROVIDER 设为 mock 先跑通。"
            )
        from openai import OpenAI  # 延迟导入

        self.client = OpenAI(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.DEEPSEEK_BASE_URL,
        )
        self.model = config.DEEPSEEK_MODEL

    def generate(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = True,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        kwargs: Dict[str, Any] = {}
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=1.1,  # 偏创意
            **kwargs,
        )
        content = resp.choices[0].message.content or ""
        if json_mode:
            return loads_lenient(content)
        return {"text": content}
