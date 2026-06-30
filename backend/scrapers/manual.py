"""手动粘贴 → ExtractedPost。永远可用的兜底路径。"""
from typing import Optional

from backend.models import ExtractedPost, ManualInput
from backend.scrapers.base import now_iso


def build_from_manual(manual: ManualInput, url: Optional[str], platform: str) -> ExtractedPost:
    tags = [t.strip().lstrip("#") for t in (manual.tags or []) if t and t.strip()]
    return ExtractedPost(
        platform=(manual.platform or platform or "unknown"),
        source_url=url,
        title=(manual.title or "").strip(),
        body=(manual.body or "").strip(),
        tags=tags,
        fetched_at=now_iso(),
        needs_manual=False,
        raw={"source": "manual"},
    )
