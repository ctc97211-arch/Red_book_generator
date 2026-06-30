"""Mock 提供方：不调用任何外部服务，按模板构造一条结构完整的「仿写」产出。

用途：没有任何 API key 时也能把「页面 → 抽取 → 生成」整条流水线跑通、看 UI 效果。
它根据 context（原帖结构化数据）生成，产出刻意标注为 mock，避免误当成真实大模型结果。
"""
from typing import Any, Dict, List, Optional

from backend.llm.base import LLMProvider

_GENERIC_TAGS = [
    "好物分享", "干货", "经验贴", "新手必看", "避雷", "种草", "日常", "宝藏",
]


def _dedup(seq: List[str], cap: int) -> List[str]:
    out: List[str] = []
    for s in seq:
        s = (s or "").strip().lstrip("#")
        if s and s not in out:
            out.append(s)
        if len(out) >= cap:
            break
    return out


class MockProvider(LLMProvider):
    name = "mock"

    def generate(
        self,
        system: str,
        user: str,
        *,
        json_mode: bool = True,
        context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        ctx = context or {}
        platform = ctx.get("platform") or "xiaohongshu"
        title = (ctx.get("title") or "").strip()
        body = (ctx.get("body") or "").strip()
        tags = ctx.get("tags") or []

        topic = title or (tags[0] if tags else "这件事")
        # 标题用更短的「核心词」，避免把原标题整句塞进去被截断
        core = tags[0] if tags else (title[:8] if title else "这件事")
        snippet = (body[:60] + "…") if len(body) > 60 else body

        new_title = f"{core}｜照着做真的不踩雷✅"
        if len(new_title) > 20:
            new_title = new_title[:20]
        new_body = "\n".join(
            line for line in [
                f"姐妹们！谁懂啊，关于「{topic}」我必须分享一下😮‍💨",
                "",
                "看完原帖整个人被戳中，于是我把重点整理出来 👇",
                "1️⃣ 先选对方向，少走弯路",
                "2️⃣ 抠好细节，体验直接翻倍",
                "3️⃣ 坚持一阵子，效果看得见",
                "",
                (f"📝 原帖要点：{snippet}" if snippet else ""),
                "",
                "你们怎么看？评论区聊聊，蹲一个互动👇",
            ] if line is not None
        )

        result = {
            "platform": platform,
            "title": new_title,
            "body": new_body,
            "tags": _dedup(list(tags) + _GENERIC_TAGS, cap=12),
            "cover_suggestion": "竖版首图：主体居中实拍，左上角放大字标题，暖色调，右下角叠一张细节小图。",
            "image_prompts": [
                f"关于「{topic}」的写实场景图，明亮自然光，ins 风格",
                "平铺俯拍的细节特写，浅色背景，整洁排版",
            ],
            "style_notes": "（mock 模式：未调用真实大模型，仅按模板演示结构。配置 DeepSeek 后可得真实仿写。）",
            "alt_titles": [
                f"关于{core}，我有3个真心话🙋",
                f"{core}别再瞎试了，看这篇就够✅",
            ],
        }
        if json_mode:
            return result
        return {"text": str(result)}
