"""Pydantic 数据契约 —— 与 .claude/skills/social-post-clone/reference/*.json 一一对应。

ExtractedPost  ←→ extraction_schema.json （抓取层的归一化输出）
GeneratedPost  ←→ output_schema.json     （Skill 仿写产出）
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

# 平台取值："xiaohongshu" | "douyin" | "kuaishou" | "unknown"


class Author(BaseModel):
    name: Optional[str] = None
    id: Optional[str] = None


class VideoInfo(BaseModel):
    cover: Optional[str] = None
    duration: Optional[float] = None
    transcript: Optional[str] = None  # 视频口播 / 字幕文字


class Metrics(BaseModel):
    likes: Optional[int] = None
    collects: Optional[int] = None
    comments: Optional[int] = None
    shares: Optional[int] = None


class ExtractedPost(BaseModel):
    """归一化的抓取结果。所有抓取器（manual / xhs / douyin / kuaishou）都产出它。"""
    platform: str = "unknown"
    source_url: Optional[str] = None
    title: str = ""
    body: str = ""
    tags: List[str] = Field(default_factory=list)
    author: Author = Field(default_factory=Author)
    images: List[str] = Field(default_factory=list)
    video: Optional[VideoInfo] = None
    metrics: Metrics = Field(default_factory=Metrics)
    raw: Dict[str, Any] = Field(default_factory=dict)
    fetched_at: Optional[str] = None
    needs_manual: bool = False


class GeneratedPost(BaseModel):
    """Skill 仿写产出。字段对齐 output_schema.json。"""
    platform: str = "unknown"
    title: str
    body: str
    tags: List[str] = Field(default_factory=list)
    cover_suggestion: Optional[str] = None
    image_prompts: List[str] = Field(default_factory=list)
    style_notes: Optional[str] = None
    alt_titles: List[str] = Field(default_factory=list)


# ---------- 请求体 ----------

class ManualInput(BaseModel):
    """抓取失败时用户手动粘贴的内容。"""
    title: Optional[str] = None
    body: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    platform: Optional[str] = None


class ExtractRequest(BaseModel):
    url: Optional[str] = None
    manual: Optional[ManualInput] = None


class GenerateOptions(BaseModel):
    tone: Optional[str] = None             # 语气：如「真诚种草」「专业」「搞笑」
    length: Optional[str] = None           # 篇幅：short | medium | long


class GenerateRequest(BaseModel):
    extracted: ExtractedPost
    options: Optional[GenerateOptions] = None


class RunRequest(BaseModel):
    """带进度的生成任务请求（/api/run）。"""
    extracted: ExtractedPost
    options: Optional[GenerateOptions] = None
    provider: Optional[str] = None   # 覆盖默认 provider（如 "n8n"）


class PipelineRunRequest(BaseModel):
    """一键流水线请求：url → 抓取 → 文案 → 图片 → 成品。"""
    url: str
    options: Optional[GenerateOptions] = None
    provider: Optional[str] = None
