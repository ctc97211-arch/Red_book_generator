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
        if ctx.get("_prompt_task") == "extra_style_prompt":
            style_label = ctx.get("style_label") or ctx.get("style_preset") or "默认风格"
            extracted = ctx.get("extracted") or {}
            topic = extracted.get("title") or ((extracted.get("tags") or ["原帖主题"])[0])
            return {
                "extra_prompt": (
                    f"请围绕「{topic}」按「{style_label}」方向二创：标题要更有点击理由，"
                    "正文先给具体场景，再拆成可执行经验，最后加入轻量互动。图片保持竖版社媒封面感，"
                    "主体清楚、留出标题空间，整体相似但原创。"
                )
            }

        platform = ctx.get("platform") or "xiaohongshu"
        title = (ctx.get("title") or "").strip()
        body = (ctx.get("body") or "").strip()
        tags = ctx.get("tags") or []
        gen_options = ctx.get("_generation_options") or {}
        content_type = gen_options.get("content_type") or "copy"
        variant_index = int(gen_options.get("variant_index") or 1)

        topic = title or (tags[0] if tags else "这件事")
        # 标题用更短的「核心词」，避免把原标题整句塞进去被截断
        core = tags[0] if tags else (title[:8] if title else "这件事")
        snippet = (body[:60] + "…") if len(body) > 60 else body

        title_suffixes = {
            "copy": ["照着做真的不踩雷", "这套思路值得收藏", "新手也能直接套用"],
            "xiaohongshu": ["照着做真的不踩雷", "我愿称之为宝藏经验", "别再盲试了"],
            "video_account": ["3 秒讲清这个关键点", "这段口播可以直接用", "一个开头抓住重点"],
            "official_account": ["从现象到方法的一次拆解", "这篇把底层逻辑讲透", "真正有效的是这几步"],
            "douyin": ["前三秒就该这么说", "短视频可以这样切入", "这个反差很适合开场"],
            "bilibili": ["适合做成一支完整视频", "这期选题可以这样展开", "标题简介脚本都齐了"],
        }
        suffix_pool = title_suffixes.get(content_type, title_suffixes["copy"])
        suffix = suffix_pool[(variant_index - 1) % len(suffix_pool)]
        new_title = f"{core}｜{suffix}"
        if len(new_title) > 20:
            new_title = new_title[:20]
        new_body = _mock_body(content_type, topic, snippet, variant_index)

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
            "style_notes": f"（mock 模式：第 {variant_index} 条裂变，未调用真实大模型，仅按模板演示结构。）",
            "alt_titles": [
                f"关于{core}，我有3个真心话",
                f"{core}别再瞎试了，看这篇就够",
            ],
        }
        if json_mode:
            return result
        return {"text": str(result)}


def _mock_body(content_type: str, topic: str, snippet: str, variant_index: int) -> str:
    source_line = f"原帖要点：{snippet}" if snippet else "原帖要点已经整理进下面结构。"
    if content_type == "video_account":
        return "\n".join([
            f"开头：如果你也在纠结「{topic}」，先别急着下结论。",
            "",
            "口播主体：",
            "第一，先把最核心的问题说清楚。",
            "第二，用一个具体场景让用户马上有画面。",
            "第三，给出一个可以立刻照做的小动作。",
            "",
            source_line,
            "",
            f"结尾：这是第 {variant_index} 个切入角度，你会怎么做？评论区告诉我。",
        ])
    if content_type == "official_account":
        return "\n".join([
            f"## 为什么「{topic}」值得重新看",
            "",
            "很多人只看到了表面的做法，但真正有价值的是背后的判断顺序。",
            "",
            "## 可以直接复用的三步",
            "1. 先确认目标，不要一上来就模仿形式。",
            "2. 再拆关键动作，把复杂问题变成可执行清单。",
            "3. 最后复盘反馈，让下一次选择更准确。",
            "",
            source_line,
            "",
            "## 结尾",
            "如果把这套方法写进自己的项目里，重点不是照搬，而是说明你如何从信息里提炼结构。",
        ])
    if content_type == "douyin":
        return "\n".join([
            f"前三秒：别再用老方法理解「{topic}」了。",
            "中段：真正拉开差距的不是技巧，而是你有没有抓住用户最在意的那个点。",
            source_line,
            f"结尾：第 {variant_index} 个版本的重点是制造反差，适合做短视频开场。",
        ])
    if content_type == "bilibili":
        return "\n".join([
            f"视频标题方向：{topic} 的完整拆解",
            "",
            "简介：这期从原内容出发，拆成背景、问题、方法和复盘四段。",
            "",
            "脚本结构：",
            "00:00 开场抛出问题",
            "00:30 解释为什么值得看",
            "01:30 拆具体方法",
            "03:00 总结可复用经验",
            "",
            source_line,
        ])
    return "\n".join([
        f"关于「{topic}」，我重新整理了一个更容易照做的版本。",
        "",
        "1. 先抓住最重要的判断点，别被细节带跑。",
        "2. 再把经验拆成步骤，新手也能跟着做。",
        "3. 最后保留自己的表达，不要直接搬运原文。",
        "",
        source_line,
        "",
        f"这是第 {variant_index} 条裂变角度，可以作为备选发布版本。",
    ])
