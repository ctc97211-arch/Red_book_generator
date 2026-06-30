"""FastAPI 应用：托管前端 + 「抽取 / 生成」API。

运行：uvicorn backend.app:app --reload   （在项目根目录执行）
"""

from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles

from backend import config, extraction_service, jobs, pipeline_jobs, skill_runtime
from backend.models import (
    ExtractedPost,
    ExtractRequest,
    GeneratedPost,
    GenerateRequest,
    PipelineRunRequest,
    RunRequest,
)
from backend.scrapers.factory import detect_platform
from backend.scrapers.manual import build_from_manual

app = FastAPI(title="模拟社交平台帖子仿写生成", version="0.1.0")


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm_provider": config.LLM_PROVIDER,
        "n8n_enabled": bool(config.N8N_WEBHOOK_URL),
        "pipeline": {
            "extract_workflow": bool(config.N8N_EXTRACT_WEBHOOK_URL),
            "rewrite_workflow": bool(config.N8N_REWRITE_WEBHOOK_URL),
            "image_workflow": bool(config.N8N_IMAGE_WEBHOOK_URL or config.IMAGE_GENERATION_API_URL),
            "tikhub_enabled": bool(config.TIKHUB_API_KEY),
        },
    }


@app.get("/api/sample")
def sample():
    """返回一份样例抽取数据，供前端「填充样例」按钮使用（无网络也能演示）。"""
    try:
        return extraction_service.load_sample()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="无样例数据")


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

    # 3) 走统一抽取服务；任何异常都回退到 needs_manual
    return extraction_service.extract_from_url(req.url)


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


@app.post("/api/pipeline/run")
def pipeline_run(req: PipelineRunRequest):
    """一键流水线：URL → 信息抓取 → 文案替换 → 图片生成 → 成品整合。"""
    url = (req.url or "").strip()
    if not url:
        raise HTTPException(status_code=400, detail="请先粘贴链接。")
    job_id = pipeline_jobs.start_job(url, req.options, req.provider)
    return {"jobId": job_id}


@app.get("/api/pipeline/jobs/{job_id}")
def pipeline_job_status(job_id: str):
    job = pipeline_jobs.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="任务不存在或已过期。")
    return job


# ---- 前端静态托管（必须放在所有 /api 路由之后）----
# html=True 时，访问 "/" 自动返回 frontend/index.html。
app.mount("/", StaticFiles(directory=str(config.FRONTEND_DIR), html=True), name="frontend")
