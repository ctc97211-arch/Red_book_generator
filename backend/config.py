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

# ---------- Skill（单一真源）路径 ----------
SKILL_DIR = PROJECT_ROOT / ".claude" / "skills" / "social-post-clone"
SKILL_REFERENCE_DIR = SKILL_DIR / "reference"
SKILL_EXAMPLES_DIR = SKILL_DIR / "examples"

# ---------- 抓取（可选 Cookie，用于 best-effort 真实解析）----------
XHS_COOKIE = os.getenv("XHS_COOKIE", "")

# ---------- 静态资源 ----------
FRONTEND_DIR = PROJECT_ROOT / "frontend"
SAMPLE_DATA_DIR = PROJECT_ROOT / "sample_data"
