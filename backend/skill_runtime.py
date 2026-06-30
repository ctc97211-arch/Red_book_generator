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


def _read(path) -> str:
    return path.read_text(encoding="utf-8")


def load_system_prompt() -> str:
    return _read(config.SKILL_REFERENCE_DIR / "prompt_template.md")


def _load_output_schema() -> str:
    return _read(config.SKILL_REFERENCE_DIR / "output_schema.json")


def _load_example() -> Optional[str]:
    path = config.SKILL_EXAMPLES_DIR / "xhs_example.json"
    return _read(path) if path.exists() else None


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
    if pref:
        msg += "额外偏好：" + "；".join(pref) + "\n"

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
    system = load_system_prompt()
    user = _build_user_message(extracted, options)
    context = extracted.model_dump()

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
