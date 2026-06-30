"""按 LLM_PROVIDER 选择提供方。延迟导入，避免未用到的 SDK / key 影响启动。"""
from typing import Optional

from backend import config
from backend.llm.base import LLMProvider


def get_llm(provider: Optional[str] = None) -> LLMProvider:
    name = (provider or config.LLM_PROVIDER or "mock").lower()
    if name == "deepseek":
        from backend.llm.deepseek import DeepSeekProvider
        return DeepSeekProvider()
    if name == "claude":
        from backend.llm.claude import ClaudeProvider
        return ClaudeProvider()
    if name == "n8n":
        from backend.llm.n8n_provider import N8nProvider
        return N8nProvider()
    if name == "mock":
        from backend.llm.mock import MockProvider
        return MockProvider()
    raise ValueError(f"未知 LLM_PROVIDER: {name}（可选 deepseek / n8n / claude / mock）")
