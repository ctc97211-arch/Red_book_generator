"""集中读取环境变量与关键路径。"""
import os
from pathlib import Path

from dotenv import load_dotenv

# 项目根 = backend/ 的上一级
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# ---------- LLM ----------
# 默认 mock：不配任何 key 也能把整条流水线跑通。配好 .env 后改为 deepseek。
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "mock").lower()

# DeepSeek（OpenAI 兼容协议）
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# Claude（可选，占位提供方）
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL", "")  # 留空用官方
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-6")

# n8n（通过 webhook 工作流执行生成）；填入 Production webhook URL 后把 LLM_PROVIDER 设为 n8n
N8N_WEBHOOK_URL = os.getenv("N8N_WEBHOOK_URL", "")
N8N_TIMEOUT = float(os.getenv("N8N_TIMEOUT", "90"))

# 分段流水线工作流。未配置时会自动回退到本地 TikHub/DeepSeek/图片接口占位。
N8N_EXTRACT_WEBHOOK_URL = os.getenv("N8N_EXTRACT_WEBHOOK_URL", "")
N8N_REWRITE_WEBHOOK_URL = os.getenv("N8N_REWRITE_WEBHOOK_URL", N8N_WEBHOOK_URL)
N8N_IMAGE_WEBHOOK_URL = os.getenv("N8N_IMAGE_WEBHOOK_URL", "")
N8N_VIDEO_WEBHOOK_URL = os.getenv("N8N_VIDEO_WEBHOOK_URL", "")

# 图片生成模型接口：按 image2 的 /v1/images/generations 和 /v1/images/edits JSON 格式直连。
IMAGE_GENERATION_API_URL = os.getenv("IMAGE_GENERATION_API_URL", "")
IMAGE_EDIT_API_URL = os.getenv("IMAGE_EDIT_API_URL", "")
if not IMAGE_EDIT_API_URL and IMAGE_GENERATION_API_URL.lower().rstrip("/").endswith("/v1/images/generations"):
    IMAGE_EDIT_API_URL = IMAGE_GENERATION_API_URL.rstrip("/")[:-len("generations")] + "edits"
IMAGE_GENERATION_API_KEY = os.getenv("IMAGE_GENERATION_API_KEY", "")
IMAGE_GENERATION_MODEL = os.getenv("IMAGE_GENERATION_MODEL", "image2")
IMAGE_GENERATION_SIZE = os.getenv("IMAGE_GENERATION_SIZE", "1024x1792")
IMAGE_GENERATION_TIMEOUT = float(os.getenv("IMAGE_GENERATION_TIMEOUT", "180"))
# 每次向图片 API 并发请求的最大张数。zexapi image2 单张 1024x1792 很重，
# 4 路并发会被服务端掐断连接，默认降到 2 更稳；机器/额度好可调大。
IMAGE_GENERATION_CONCURRENCY = max(1, int(os.getenv("IMAGE_GENERATION_CONCURRENCY", "2")))
# 单张图片遇到「服务端断连/不完整响应」等临时错误时的重试次数。
IMAGE_GENERATION_RETRIES = max(0, int(os.getenv("IMAGE_GENERATION_RETRIES", "2")))

# Gemini 视频理解：直接分析可访问的视频 URL / YouTube URL，输出结构化抓取信息。
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_API_BASE_URL = os.getenv("GEMINI_API_BASE_URL", "https://generativelanguage.googleapis.com")
GEMINI_API_KEY_HEADER = os.getenv("GEMINI_API_KEY_HEADER", "x-goog-api-key")
GEMINI_VIDEO_MODEL = os.getenv("GEMINI_VIDEO_MODEL", "gemini-3.5-flash")
GEMINI_VIDEO_TIMEOUT = float(os.getenv("GEMINI_VIDEO_TIMEOUT", "180"))
GEMINI_VIDEO_DEFAULT_MIME_TYPE = os.getenv("GEMINI_VIDEO_DEFAULT_MIME_TYPE", "video/mp4")
GEMINI_VIDEO_AUTO_EXTRACT = os.getenv("GEMINI_VIDEO_AUTO_EXTRACT", "true").lower() in {"1", "true", "yes", "on"}
GEMINI_VIDEO_MAX_MB = float(os.getenv("GEMINI_VIDEO_MAX_MB", "80"))
# 遇到「连接被对端断开」等瞬时网络错误（常见于走代理访问 Google）时的额外重试次数。
GEMINI_VIDEO_MAX_RETRIES = int(os.getenv("GEMINI_VIDEO_MAX_RETRIES", "2"))

# 视频音频转写。默认 generic 兼容旧的 multipart ASR；aliyun_tingwu 走通义听悟离线任务。
AUDIO_TRANSCRIPTION_PROVIDER = os.getenv("AUDIO_TRANSCRIPTION_PROVIDER", "generic").lower()
AUDIO_TRANSCRIPTION_API_URL = os.getenv("AUDIO_TRANSCRIPTION_API_URL", "")
AUDIO_TRANSCRIPTION_API_KEY = os.getenv("AUDIO_TRANSCRIPTION_API_KEY", "")
AUDIO_TRANSCRIPTION_API_KEY_HEADER = os.getenv("AUDIO_TRANSCRIPTION_API_KEY_HEADER", "Authorization")
AUDIO_TRANSCRIPTION_MODEL = os.getenv("AUDIO_TRANSCRIPTION_MODEL", "")
AUDIO_TRANSCRIPTION_LANGUAGE = os.getenv("AUDIO_TRANSCRIPTION_LANGUAGE", "zh")
AUDIO_TRANSCRIPTION_RESPONSE_FORMAT = os.getenv("AUDIO_TRANSCRIPTION_RESPONSE_FORMAT", "json")
AUDIO_TRANSCRIPTION_FILE_FIELD = os.getenv("AUDIO_TRANSCRIPTION_FILE_FIELD", "file")
AUDIO_TRANSCRIPTION_TIMEOUT = float(os.getenv("AUDIO_TRANSCRIPTION_TIMEOUT", "180"))
AUDIO_TRANSCRIPTION_MAX_MB = float(os.getenv("AUDIO_TRANSCRIPTION_MAX_MB", "80"))
AUDIO_TRANSCRIPTION_AUTO_EXTRACT = os.getenv("AUDIO_TRANSCRIPTION_AUTO_EXTRACT", "true").lower() in {"1", "true", "yes", "on"}
AUDIO_TRANSCRIPTION_SAMPLE_RATE = int(os.getenv("AUDIO_TRANSCRIPTION_SAMPLE_RATE", "16000"))
AUDIO_TRANSCRIPTION_BITRATE = os.getenv("AUDIO_TRANSCRIPTION_BITRATE", "64k")
FFMPEG_BIN = os.getenv("FFMPEG_BIN", "")

# 阿里云通义听悟 OpenAPI。AccessKey 也兼容阿里云官方环境变量名。
ALIYUN_TINGWU_ACCESS_KEY_ID = (
    os.getenv("ALIYUN_TINGWU_ACCESS_KEY_ID")
    or os.getenv("ALIBABA_CLOUD_ACCESS_KEY_ID", "")
)
ALIYUN_TINGWU_ACCESS_KEY_SECRET = (
    os.getenv("ALIYUN_TINGWU_ACCESS_KEY_SECRET")
    or os.getenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET", "")
)
ALIYUN_TINGWU_APP_KEY = os.getenv("ALIYUN_TINGWU_APP_KEY", "")
ALIYUN_TINGWU_ENDPOINT = os.getenv("ALIYUN_TINGWU_ENDPOINT", "tingwu.cn-beijing.aliyuncs.com")
ALIYUN_TINGWU_REGION_ID = os.getenv("ALIYUN_TINGWU_REGION_ID", "cn-beijing")
ALIYUN_TINGWU_SOURCE_LANGUAGE = os.getenv("ALIYUN_TINGWU_SOURCE_LANGUAGE", "cn")
ALIYUN_TINGWU_OUTPUT_LEVEL = int(os.getenv("ALIYUN_TINGWU_OUTPUT_LEVEL", "1"))
ALIYUN_TINGWU_POLL_INTERVAL = float(os.getenv("ALIYUN_TINGWU_POLL_INTERVAL", "5"))
ALIYUN_TINGWU_TASK_TIMEOUT = float(os.getenv("ALIYUN_TINGWU_TASK_TIMEOUT", "600"))
ALIYUN_TINGWU_DIARIZATION_ENABLED = os.getenv("ALIYUN_TINGWU_DIARIZATION_ENABLED", "false").lower() in {"1", "true", "yes", "on"}
ALIYUN_TINGWU_TRANSCRIPTION_MODEL = os.getenv("ALIYUN_TINGWU_TRANSCRIPTION_MODEL", "")

# ---------- Skill（单一真源）路径 ----------
SKILL_DIR = PROJECT_ROOT / ".claude" / "skills" / "social-post-clone"
SKILL_REFERENCE_DIR = SKILL_DIR / "reference"
SKILL_EXAMPLES_DIR = SKILL_DIR / "examples"

# ---------- 抓取（可选 Cookie，用于 best-effort 真实解析）----------
XHS_COOKIE = os.getenv("XHS_COOKIE", "")

# ---------- TikHub（聚合抓取 API，小红书/抖音/快手统一稳定抓取）----------
# 文档 https://docs.tikhub.io ；填入 KEY 后三平台抓取自动改走 TikHub，留空则回退本地 best-effort。
TIKHUB_API_KEY = os.getenv("TIKHUB_API_KEY", "")
TIKHUB_BASE_URL = os.getenv("TIKHUB_BASE_URL", "https://api.tikhub.io")
TIKHUB_TIMEOUT = float(os.getenv("TIKHUB_TIMEOUT", "30"))
TIKHUB_BILIBILI_ENDPOINT = os.getenv(
    "TIKHUB_BILIBILI_ENDPOINT",
    "/api/v1/bilibili/web/fetch_one_video",
)
TIKHUB_BILIBILI_URL_ENDPOINT = os.getenv(
    "TIKHUB_BILIBILI_URL_ENDPOINT",
    "/api/v1/bilibili/web/fetch_video_play_info",
)

# ---------- 极致了 / 大家啦（公众号、视频号抓取 API）----------
# 极致了接口的账号、附加码、端点权限可能因套餐不同而不同，所以这里做成可配置适配层。
JIZHILE_API_KEY = os.getenv("JIZHILE_API_KEY", "")
JIZHILE_BASE_URL = os.getenv("JIZHILE_BASE_URL", "https://www.dajiala.com")
JIZHILE_TIMEOUT = float(os.getenv("JIZHILE_TIMEOUT", "30"))
JIZHILE_HTTP_METHOD = os.getenv("JIZHILE_HTTP_METHOD", "POST").upper()
JIZHILE_PAYLOAD_STYLE = os.getenv("JIZHILE_PAYLOAD_STYLE", "form").lower()  # form | json
JIZHILE_API_KEY_FIELD = os.getenv("JIZHILE_API_KEY_FIELD", "key")
JIZHILE_API_KEY_HEADER = os.getenv("JIZHILE_API_KEY_HEADER", "")
JIZHILE_VERIFYCODE = os.getenv("JIZHILE_VERIFYCODE", "")
JIZHILE_OFFICIAL_ACCOUNT_ENDPOINT = os.getenv("JIZHILE_OFFICIAL_ACCOUNT_ENDPOINT", "")
JIZHILE_VIDEO_ACCOUNT_ENDPOINT = (
    os.getenv("JIZHILE_VIDEO_ACCOUNT_ENDPOINT")
    or "/fbmain/monitor/v3/wxvideo"
)

# ---------- 静态资源 ----------
FRONTEND_DIR = PROJECT_ROOT / "frontend"
SAMPLE_DATA_DIR = PROJECT_ROOT / "sample_data"
