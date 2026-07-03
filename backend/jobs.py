"""任务编排 + 进度状态（驱动前端进度条）。

/api/run 创建一个任务并在后台线程跑「解析输入 → 调用 n8n 创作 → 整理结果 → 完成」，
每个阶段更新内存中的进度（percent / stage / message）。前端轮询 /api/jobs/{id} 渲染进度条。
n8n 不可用时自动回退到本地 deepseek / mock。

注：进度存于内存字典，适用于单进程开发（uvicorn 默认单 worker）。多 worker 部署需换 Redis 等共享存储。
"""
import threading
import time
import uuid
from typing import Any, Dict, Optional

from backend import config, skill_runtime
from backend.models import ExtractedPost, GenerateOptions

JOBS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()


def _update(job_id: str, **fields: Any) -> None:
    with _LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(fields)


def get_job(job_id: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        return dict(JOBS[job_id]) if job_id in JOBS else None


def _fallback_provider() -> str:
    return "deepseek" if config.DEEPSEEK_API_KEY else "mock"


def _run(job_id: str, extracted: ExtractedPost, options: Optional[GenerateOptions], provider: Optional[str]) -> None:
    try:
        _update(job_id, percent=12, stage="解析输入", message="读取原帖信息、装配 Skill 规范…")
        primary = (provider or config.LLM_PROVIDER or "mock").lower()
        options = skill_runtime.resolve_extra_prompt(extracted, options, provider)

        if primary == "n8n":
            _update(job_id, percent=40, stage="调用 n8n 工作流", message="DeepSeek 创作仿写中…", provider="n8n")
        else:
            _update(job_id, percent=40, stage="生成中", message=f"{primary} 创作仿写中…", provider=primary)

        used = primary
        fallback_note = None
        try:
            gp = skill_runtime.generate_post(extracted, options, provider=primary)
        except Exception as exc:
            if primary == "n8n":
                fb = _fallback_provider()
                _update(job_id, percent=58, stage="回退本地模型",
                        message=f"n8n 不可用，改用 {fb} 继续…", provider=fb)
                gp = skill_runtime.generate_post(extracted, options, provider=fb)
                used = fb
                fallback_note = f"n8n 调用失败（{exc}），已回退 {fb}"
            else:
                raise

        _update(job_id, percent=88, stage="整理结果", message="排版、标签与备选标题整理…")
        _update(
            job_id,
            percent=100,
            status="done",
            stage="完成",
            message="生成完成 🎉",
            result=gp.model_dump(),
            provider=used,
            fallback=fallback_note,
        )
    except Exception as exc:
        _update(job_id, status="error", stage="出错", message=str(exc), error=str(exc))


def start_job(extracted: ExtractedPost, options: Optional[GenerateOptions] = None, provider: Optional[str] = None) -> str:
    job_id = uuid.uuid4().hex[:12]
    with _LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "status": "running",
            "percent": 4,
            "stage": "排队中",
            "message": "任务已创建…",
            "provider": None,
            "fallback": None,
            "result": None,
            "error": None,
            "created_at": time.time(),
        }
    thread = threading.Thread(target=_run, args=(job_id, extracted, options, provider), daemon=True)
    thread.start()
    return job_id
