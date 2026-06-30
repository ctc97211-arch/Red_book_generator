"""Claude 提供方（占位，但已可用：装好 anthropic 且配置 key 即生效）。"""
from typing import Any, Dict, Optional

from backend import config
from backend.llm.base import LLMProvider, loads_lenient


class ClaudeProvider(LLMProvider):
    name = "claude"

    def __init__(self) -> None:
        if not config.ANTHROPIC_API_KEY:
            raise RuntimeError("缺少 ANTHROPIC_API_KEY。")
        try:
            from anthropic import Anthropic  # 延迟导入
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError("未安装 anthropic：pip install anthropic") from exc

        kw: Dict[str, Any] = {"api_key": config.ANTHROPIC_API_KEY}
        if config.ANTHROPIC_BASE_URL:
            kw["base_url"] = config.ANTHROPIC_BASE_URL
        self.client = Anthropic(**kw)
        self.model = config.ANTHROPIC_MODEL

    def generate(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = True,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        sys_prompt = system + ("\n\n只输出一个 JSON 对象，不要多余文字。" if json_mode else "")
        msg = self.client.messages.create(
            model=self.model,
            max_tokens=2048,
            temperature=1.0,
            system=sys_prompt,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(
            getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text"
        )
        if json_mode:
            return loads_lenient(text)
        return {"text": text}
