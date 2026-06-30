"""LLM 提供方抽象接口。所有提供方实现同一个 generate()。"""
import json as _json
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def generate(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = True,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """根据 system / user 提示生成内容。

        json_mode=True 时返回解析后的 dict；否则返回 {"text": "..."}。
        context 携带结构化的原帖数据，真实大模型可忽略，mock 用它构造产出。
        """
        raise NotImplementedError


def loads_lenient(text: str) -> Dict[str, Any]:
    """尽量把 LLM 文本解析成 JSON dict：去 ``` 包裹、截取首尾花括号。"""
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text).strip()
    try:
        return _json.loads(text)
    except Exception:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return _json.loads(text[start : end + 1])
        raise
