"""Skill 运行时 —— 「单一真源」的程序侧实现。

它读取 social-post-clone Skill 里**同一批**规范文件：
  - reference/prompt_template.md  → 作为 system 提示（生成规则 + 大标题评分细则 + 平台风格）
  - reference/output_schema.json  → 注入 user 提示，约束输出结构
  - examples/xhs_example.json     → few-shot 示例
然后调用所选 LLM 生成，并把产出解析、清洗、校验为 GeneratedPost。

与人在 Claude Code 里手动触发该 Skill 用的是**完全相同**的文件，因此两端产出结构一致。
文件每次按需读取（不缓存），改 Skill 即时生效。
"""
import json
from typing import Any, Dict, Optional

from backend import config
from backend.llm.factory import get_llm
from backend.models import ExtractedPost, GeneratedPost, GenerateOptions


STYLE_PRESET_LABELS = {
    "xhs_hot": "小红书爆款种草",
    "professional_review": "专业测评",
    "emotional_resonance": "情绪共鸣",
    "direct_conversion": "强转化种草",
    "storytelling": "故事化表达",
}


def _read(path) -> str:
    return path.read_text(encoding="utf-8")


def load_system_prompt() -> str:
    return _read(config.SKILL_REFERENCE_DIR / "prompt_template.md")


def _load_output_schema() -> str:
    return _read(config.SKILL_REFERENCE_DIR / "output_schema.json")


def _load_example() -> Optional[str]:
    path = config.SKILL_EXAMPLES_DIR / "xhs_example.json"
    return _read(path) if path.exists() else None


def _clean_prompt(value: Optional[str], limit: int = 1200) -> Optional[str]:
    clean = " ".join(str(value or "").split())
    return clean[:limit] if clean else None


def resolve_extra_prompt(
    extracted: ExtractedPost,
    options: Optional[GenerateOptions] = None,
    provider: Optional[str] = None,
) -> GenerateOptions:
    """把用户选择的风格或自定义内容，解析成后续模型可用的隐藏额外提示词。"""
    base = options or GenerateOptions()
    if base.extra_prompt:
        return base.model_copy(update={"extra_prompt": _clean_prompt(base.extra_prompt)})

    mode = (base.extra_prompt_mode or "").lower()
    custom_prompt = _clean_prompt(base.custom_extra_prompt)
    style_preset = _clean_prompt(base.style_preset, limit=80)

    if mode == "custom" or (custom_prompt and not style_preset):
        return base.model_copy(update={"extra_prompt": custom_prompt})
    if mode == "none" or not style_preset:
        return base.model_copy(update={"extra_prompt": None})

    extra_prompt = _generate_style_extra_prompt(extracted, style_preset, provider)
    return base.model_copy(update={"extra_prompt": extra_prompt})


def _generate_style_extra_prompt(
    extracted: ExtractedPost,
    style_preset: str,
    provider: Optional[str] = None,
) -> str:
    style_label = STYLE_PRESET_LABELS.get(style_preset, style_preset)
    extracted_json = json.dumps(extracted.model_dump(), ensure_ascii=False, indent=2)
    system = (
        "你是内容策略助手。你的任务不是直接写成品文案，而是根据原帖信息和用户选择的风格，"
        "写一段给后续文案生成模型和图片生成模型使用的隐藏额外提示词。"
        "提示词要具体、可执行，包含表达角度、语气、结构、视觉方向，但不能要求照搬原帖。"
        "只输出 JSON：{\"extra_prompt\":\"...\"}。"
    )
    user = (
        f"用户选择的生成风格：{style_label}\n\n"
        "原帖信息：\n"
        f"```json\n{extracted_json}\n```\n\n"
        "请写 120-260 字的隐藏额外提示词，后续会同时交给文案模型和图片模型使用。"
    )
    try:
        llm = get_llm(_prompt_provider(provider))
        data = llm.generate(
            system,
            user,
            json_mode=True,
            context={
                "_prompt_task": "extra_style_prompt",
                "style_preset": style_preset,
                "style_label": style_label,
                "extracted": extracted.model_dump(),
            },
        )
        prompt = _clean_prompt(
            data.get("extra_prompt") or data.get("prompt") or data.get("text")
            if isinstance(data, dict)
            else None
        )
        if prompt:
            return prompt
    except Exception:
        pass
    return _fallback_style_prompt(style_label, extracted)


def _prompt_provider(provider: Optional[str]) -> str:
    preferred = (provider or config.LLM_PROVIDER or "").lower()
    if preferred == "n8n" and (config.N8N_REWRITE_WEBHOOK_URL or config.N8N_WEBHOOK_URL):
        return "n8n"
    if preferred:
        return preferred
    if config.DEEPSEEK_API_KEY:
        return "deepseek"
    if config.ANTHROPIC_API_KEY:
        return "claude"
    return "mock"


def _fallback_style_prompt(style_label: str, extracted: ExtractedPost) -> str:
    topic = extracted.title or (extracted.tags[0] if extracted.tags else "原帖主题")
    return (
        f"请围绕「{topic}」按「{style_label}」方向二创：标题要有明确钩子，正文先给读者一个具体场景，"
        "再拆成可执行的经验或观点，最后保留互动引导。图片方向保持竖版社媒封面感，画面干净、主体清楚、"
        "留出标题排版空间；整体要相似但原创，不直接搬运原文表达。"
    )


def _build_user_message(extracted: ExtractedPost, options: Optional[GenerateOptions]) -> str:
    extracted_json = json.dumps(extracted.model_dump(), ensure_ascii=False, indent=2)
    out_schema = _load_output_schema()
    example = _load_example()

    msg = (
        "下面是抽取到的【原帖信息】(JSON)：\n"
        f"```json\n{extracted_json}\n```\n"
    )
    pref = []
    if options and options.tone:
        pref.append(f"语气偏好：{options.tone}")
    if options and options.length:
        pref.append(f"篇幅偏好：{options.length}")
    if options and options.content_type:
        pref.append(f"生成类型：{_content_type_label(options.content_type)}")
    if options and options.extra_prompt:
        pref.append(f"额外提示词：{options.extra_prompt}")
    if options and options.variant_total and options.variant_total > 1:
        pref.append(
            f"裂变要求：这是第 {options.variant_index or 1}/{options.variant_total} 条，"
            "必须和其他裂变结果在标题角度、正文结构、表达切入点上明显不同，但仍基于同一份原帖信息。"
        )
    if pref:
        msg += "额外偏好：" + "；".join(pref) + "\n"
    if options and options.content_type:
        msg += _content_type_instruction(options.content_type) + "\n"

    msg += (
        "\n请据此仿写出一条新帖子，并严格输出符合下面 output_schema 的【一个 JSON 对象】：\n"
        f"```json\n{out_schema}\n```\n"
    )
    if example:
        msg += (
            "\n参考示例（学习 input→output 的风格与结构，切勿照搬其具体内容）：\n"
            f"```json\n{example}\n```\n"
        )
    return msg


def _content_type_label(content_type: str) -> str:
    labels = {
        "copy": "普通文案",
        "xiaohongshu": "小红书图文",
        "video_account": "视频号短视频口播/标题",
        "official_account": "公众号文章",
        "douyin": "抖音短视频文案",
        "bilibili": "B 站视频文案",
    }
    return labels.get(content_type, content_type)


def _content_type_instruction(content_type: str) -> str:
    if content_type == "video_account":
        return (
            "生成类型要求：请写成视频号可用的短视频文案，正文要包含开头钩子、口播主体、结尾互动，"
            "句子更适合朗读，不要写成纯图文笔记。"
        )
    if content_type == "official_account":
        return (
            "生成类型要求：请写成公众号文章，正文要有清晰小标题、段落推进和完整观点，"
            "比普通社媒文案更适合长阅读。"
        )
    if content_type == "douyin":
        return "生成类型要求：请写成抖音短视频文案，强调前三秒吸引力、口播节奏和评论区互动。"
    if content_type == "bilibili":
        return "生成类型要求：请写成 B 站视频文案，结构要适合视频标题、简介和分段脚本。"
    if content_type == "xiaohongshu":
        return "生成类型要求：请写成小红书图文笔记，标题要有点击欲，正文要有经验感和标签感。"
    return "生成类型要求：请写成可直接发布的普通文案，重点放在表达清晰、可复制和可转发。"


def _sanitize(data: Dict[str, Any], extracted: ExtractedPost) -> Dict[str, Any]:
    if not isinstance(data, dict):
        raise ValueError("LLM 未返回 JSON 对象")
    data = dict(data)
    data.setdefault("platform", extracted.platform or "unknown")

    tags = data.get("tags") or []
    if isinstance(tags, str):
        tags = [tags]
    data["tags"] = [str(t).strip().lstrip("#") for t in tags if str(t).strip()]

    for key in ("alt_titles", "image_prompts"):
        val = data.get(key)
        if val is None:
            data[key] = []
        elif isinstance(val, str):
            data[key] = [val]
    return data


def generate_post(
    extracted: ExtractedPost,
    options: Optional[GenerateOptions] = None,
    provider: Optional[str] = None,
) -> GeneratedPost:
    """对一份抽取结果执行 Skill 仿写，返回 GeneratedPost。"""
    llm = get_llm(provider)
    options = resolve_extra_prompt(extracted, options, provider)
    system = load_system_prompt()
    user = _build_user_message(extracted, options)
    context = extracted.model_dump()
    if options:
        context["_generation_options"] = options.model_dump()

    last_err: Optional[Exception] = None
    for attempt in range(2):  # 失败纠错重试一次
        try:
            data = llm.generate(system, user, json_mode=True, context=context)
            data = _sanitize(data, extracted)
            return GeneratedPost(**data)
        except Exception as exc:  # 解析/校验失败 → 追加纠错提示重试
            last_err = exc
            user += (
                f"\n\n[注意] 上次输出无法解析为目标结构（{exc}）。"
                "请只返回一个合法 JSON 对象，字段严格匹配 output_schema，不要多余文字。"
            )
    raise RuntimeError(f"生成失败：{last_err}")
