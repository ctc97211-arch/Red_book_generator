"""FastAPI 应用：托管前端 + 「抽取 / 生成」API。

运行：uvicorn backend.app:app --reload   （在项目根目录执行）
"""
import json
import logging

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from backend import config, jobs, skill_runtime
from backend.models import (
    ExtractedPost,
    ExtractRequest,
    GeneratedPost,
    GenerateRequest,
    RunRequest,
)
from backend.scrapers.factory import detect_platform, get_scraper
from backend.scrapers.manual import build_from_manual

log = logging.getLogger("uvicorn.error")
app = FastAPI(title="模拟社交平台帖子仿写生成", version="0.1.0")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm_provider": config.LLM_PROVIDER,
        "n8n_enabled": bool(config.N8N_WEBHOOK_URL),
    }


@app.get("/api/sample")
def sample():
    """返回一份样例抽取数据，供前端「填充样例」按钮使用（无网络也能演示）。"""
    path = config.SAMPLE_DATA_DIR / "xhs_sample.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="无样例数据")
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/api/extract", response_model=ExtractedPost)
def extract(req: ExtractRequest):
    """抓取链接内容 → 归一化 ExtractedPost。失败则 needs_manual=true。"""
    platform = detect_platform(req.url or "")

    # 1) 用户已手动粘贴 → 直接采用（兜底，永远可用）
    if req.manual and (req.manual.body or req.manual.title):
        return build_from_manual(req.manual, req.url, platform)

    # 2) 既无链接也无手动内容
    if not req.url:
        raise HTTPException(status_code=400, detail="请提供链接 url，或手动粘贴 manual 内容。")

    # 3) 走平台抓取器；任何异常都回退到 needs_manual
    scraper = get_scraper(platform)
    if scraper is None:
        return ExtractedPost(
            platform=platform, source_url=req.url, needs_manual=True,
            raw={"note": f"无法识别或暂不支持的平台：{platform}。请手动粘贴正文。"},
        )
    try:
        return scraper.fetch(req.url)
    except Exception as exc:  # 理论上抓取器内部已兜底，这里再保一层
        log.exception("scrape failed")
        return ExtractedPost(
            platform=platform, source_url=req.url, needs_manual=True,
            raw={"note": f"抓取异常：{exc}。请手动粘贴正文。"},
        )


@app.post("/api/generate", response_model=GeneratedPost)
def generate(req: GenerateRequest):
    """对抽取结果执行 Skill 仿写 → GeneratedPost。"""
    if not (req.extracted.body or req.extracted.title):
        raise HTTPException(status_code=400, detail="缺少可用于生成的内容（title / body 至少其一）。")
    try:
        return skill_runtime.generate_post(req.extracted, req.options)
    except Exception as exc:
        log.exception("generate failed")
        raise HTTPException(status_code=502, detail=f"生成失败：{exc}")


@app.post("/api/run")
def run(req: RunRequest):
    """创建带进度的生成任务，立即返回 jobId；前端轮询 /api/jobs/{id}。"""
    if not (req.extracted.body or req.extracted.title):
        raise HTTPException(status_code=400, detail="缺少可用于生成的内容（title / body 至少其一）。")
    job_id = jobs.start_job(req.extracted, req.options, req.provider)
    return {"jobId": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    job = jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在或已过期。")
    return job


# ---- 前端静态托管（必须放在所有 /api 路由之后）----
# html=True 时，访问 "/" 自动返回 frontend/index.html。
app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIR), html=True), name="frontend")
