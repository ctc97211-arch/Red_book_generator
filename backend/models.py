"""Pydantic 数据契约 —— 与 .claude/skills/social-post-clone/reference/*.json 一一对应。

ExtractedPost  ←→ extraction_schema.json （抓取层的归一化输出）
GeneratedPost  ←→ output_schema.json     （Skill 仿写产出）
"""
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

# 平台取值：
# "xiaohongshu" | "douyin" | "kuaishou" | "bilibili" |
# "wechat_article" | "wechat_video" | "unknown"


class Author(BaseModel):
    name: Optional[str] = None
    id: Optional[str] = None


class VideoInfo(BaseModel):
    url: Optional[str] = None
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
    platform: Optional[str] = None       # 用户识别：指定链接平台，auto/空值则后端按域名默认识别
    source_type: Optional[str] = None    # 用户识别：auto | note | video | article


class VideoAnalyzeRequest(BaseModel):
    """Gemini 视频理解入口：直接分析可访问的视频 URL / YouTube URL。"""
    video_url: str
    source_url: Optional[str] = None
    platform: Optional[str] = None
    mime_type: Optional[str] = None


class GenerateOptions(BaseModel):
    tone: Optional[str] = None             # 语气：如「真诚种草」「专业」「搞笑」
    length: Optional[str] = None           # 篇幅：short | medium | long
    content_type: Optional[str] = None     # 生成类型：copy | video_account | official_account | xiaohongshu 等
    extra_prompt_mode: Optional[str] = None  # 额外提示词模式：style | custom | none
    style_preset: Optional[str] = None       # 用户选择的生成风格，由后端转成隐藏额外提示词
    custom_extra_prompt: Optional[str] = None  # 用户手写的额外提示词
    extra_prompt: Optional[str] = None       # 后端解析后的隐藏额外提示词，传给文案和图片模型
    image_mode: Optional[str] = None         # 图片模式：high_fidelity 文生图 | replicate 图生图
    image_count: Optional[int] = None        # 每条生成的配图数量，默认与原链接图片数量一致
    variant_index: Optional[int] = None    # 裂变内部字段：第几条
    variant_total: Optional[int] = None    # 裂变内部字段：总条数


class GenerateRequest(BaseModel):
    extracted: ExtractedPost
    options: Optional[GenerateOptions] = None


class RunRequest(BaseModel):
    """带进度的生成任务请求（/api/run）。"""
    extracted: ExtractedPost
    options: Optional[GenerateOptions] = None
    provider: Optional[str] = None   # 覆盖默认 provider（如 "n8n"）


class PipelineRunRequest(BaseModel):
    """一键流水线请求：url/extracted → 抓取或采用编辑信息 → 多次裂变 → 图片 → 成品。"""
    url: Optional[str] = None
    extracted: Optional[ExtractedPost] = None
    platform: Optional[str] = None
    source_type: Optional[str] = None
    options: Optional[GenerateOptions] = None
    provider: Optional[str] = None
    variant_count: int = Field(default=1, ge=1, le=10)
