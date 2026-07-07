"""历史记录存储：把每次生成的成品以「纯文本 JSON」落盘，供后台/前端回看。

设计取舍（对齐 CLAUDE.md「beginner-readable」）：
- 每个任务存一个文件 data/history/{job_id}.json，方便直接翻看、单独删除。
- 图片采用「混合存储」，尽量省空间又保证一定能预览：
  * 图片是远程链接 → 只存链接，不下载，几乎不占空间。
  * 图片是 base64 内联数据（data:）→ 没有远程链接可用，解码后存成本地小文件
    data/history/media/{job_id}_{n}.png，JSON 里只留 /history-media/... 路径。
  这样历史 JSON 依然很小，图片也能永久预览。
"""
import base64
import json
import re
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend import config

HISTORY_DIR: Path = config.PROJECT_ROOT / "data" / "history"
MEDIA_DIR: Path = HISTORY_DIR / "media"
MEDIA_URL_PREFIX = "/history-media"
_LOCK = threading.Lock()
_MAX_RECORDS = 500  # 超出后自动清理最旧的，避免无限增长

_DATA_URL_RE = re.compile(r"data:(image/[\w.+-]+)?;base64,(.*)", re.DOTALL)


def _ensure_dir() -> None:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)


def _ensure_media_dir() -> None:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)


def _save_data_url(job_id: str, data_url: str, counter: Dict[str, int]) -> Optional[str]:
    """把一张 base64 图片解码存为本地文件，返回可访问路径；失败返回 None。"""
    match = _DATA_URL_RE.match(data_url)
    if not match:
        return None
    mime = match.group(1) or "image/png"
    ext = mime.split("/")[-1].split("+")[0] or "png"
    if ext == "jpeg":
        ext = "jpg"
    try:
        raw = base64.b64decode(match.group(2))
    except Exception:
        return None
    _ensure_media_dir()
    counter["n"] += 1
    filename = f"{_safe_id(job_id)}_{counter['n']}.{ext}"
    (MEDIA_DIR / filename).write_bytes(raw)
    return f"{MEDIA_URL_PREFIX}/{filename}"


def _localize_images(artifact: Any, job_id: str) -> Any:
    """远程链接原样保留；base64 图片落成本地文件并改写为本地路径。"""
    if not isinstance(artifact, dict):
        return artifact

    counter = {"n": 0}

    def handle(images: Any) -> Any:
        out = []
        for img in images or []:
            if not isinstance(img, dict):
                out.append(img)
                continue
            url = img.get("url")
            if isinstance(url, str) and url.startswith("data:"):
                saved = _save_data_url(job_id, url, counter)
                item = dict(img)
                item["url"] = saved
                if not saved:
                    item["storage_note"] = "内联图片保存失败"
                out.append(item)
            else:
                out.append(img)
        return out

    data = dict(artifact)
    if "images" in data:
        data["images"] = handle(data.get("images"))
    if isinstance(data.get("variants"), list):
        data["variants"] = [
            {**v, "images": handle(v.get("images"))} if isinstance(v, dict) else v
            for v in data["variants"]
        ]
    return data


def save(job_id: str, artifact: Dict[str, Any], created_at: Optional[float] = None) -> None:
    """把一条完成的成品写入历史。任何异常都不应影响主流程。"""
    if not isinstance(artifact, dict):
        return
    slim = _localize_images(artifact, job_id)
    copy_data = slim.get("copy") or {}
    extracted = slim.get("extracted") or {}
    record = {
        "id": job_id,
        "created_at": created_at or time.time(),
        "saved_at": time.time(),
        "title": copy_data.get("title") or extracted.get("title") or "未命名",
        "platform": extracted.get("platform") or "unknown",
        "variant_count": slim.get("variant_count") or len(slim.get("variants") or []) or 1,
        "status": slim.get("status") or (slim.get("diagnostics") or {}).get("overall") or "done",
        "artifact": slim,
    }
    with _LOCK:
        _ensure_dir()
        path = HISTORY_DIR / f"{job_id}.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        _prune_locked()


def _cover_url(artifact: Any) -> Optional[str]:
    if not isinstance(artifact, dict):
        return None
    for variant in artifact.get("variants") or []:
        if isinstance(variant, dict):
            for img in variant.get("images") or []:
                if isinstance(img, dict) and img.get("url"):
                    return img["url"]
    for img in artifact.get("images") or []:
        if isinstance(img, dict) and img.get("url"):
            return img["url"]
    return None


def _summary(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": record.get("id"),
        "created_at": record.get("created_at"),
        "title": record.get("title") or "未命名",
        "platform": record.get("platform") or "unknown",
        "variant_count": record.get("variant_count") or 1,
        "status": record.get("status") or (record.get("artifact") or {}).get("status") or "done",
        "cover_url": _cover_url(record.get("artifact")),
    }


def _read(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def list_records() -> List[Dict[str, Any]]:
    """返回按时间倒序的历史摘要（不含完整正文，列表更轻）。"""
    with _LOCK:
        _ensure_dir()
        records = [rec for rec in (_read(p) for p in HISTORY_DIR.glob("*.json")) if rec]
    records.sort(key=lambda r: r.get("created_at") or 0, reverse=True)
    return [_summary(rec) for rec in records]


def get_record(job_id: str) -> Optional[Dict[str, Any]]:
    with _LOCK:
        path = HISTORY_DIR / f"{_safe_id(job_id)}.json"
        if not path.exists():
            return None
        return _read(path)


def delete_record(job_id: str) -> bool:
    with _LOCK:
        sid = _safe_id(job_id)
        path = HISTORY_DIR / f"{sid}.json"
        existed = path.exists()
        if existed:
            path.unlink()
        _delete_media_for(sid)
        return existed


def _delete_media_for(sid: str) -> None:
    """删除某条记录的本地图片文件（如果有）。"""
    if not sid or not MEDIA_DIR.exists():
        return
    for media in MEDIA_DIR.glob(f"{sid}_*"):
        try:
            media.unlink()
        except OSError:
            pass


def _safe_id(job_id: str) -> str:
    """任务 id 只允许字母数字，防止目录穿越。"""
    return "".join(ch for ch in str(job_id) if ch.isalnum())


def _prune_locked() -> None:
    """调用方需已持锁：超过上限时删掉最旧的历史文件及其本地图片。"""
    paths = sorted(HISTORY_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for stale in paths[_MAX_RECORDS:]:
        try:
            stale.unlink()
        except OSError:
            pass
        _delete_media_for(stale.stem)
