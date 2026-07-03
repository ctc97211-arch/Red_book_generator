"""Create or update an n8n workflow from a local workflow JSON export.

Environment variables:
  N8N_API_URL       Example: https://cctc.app.n8n.cloud
  N8N_API_KEY       n8n API key, sent as X-N8N-API-KEY
  N8N_WORKFLOW_ID   Optional. If set, update this workflow; otherwise create one.

Usage:
  python scripts/sync_n8n_workflow.py n8n/workflows/red-book-generator-full-sync.json
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict


API_PATH = "/api/v1/workflows"


def _workflow_payload(path: Path) -> Dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    # The n8n API accepts workflow content fields, but local exports may contain
    # read-only metadata. Keep only the portable workflow fields.
    return {
        "name": data["name"],
        "nodes": data.get("nodes", []),
        "connections": data.get("connections", {}),
        "settings": data.get("settings", {}),
        "staticData": data.get("staticData"),
        "pinData": data.get("pinData", {}),
        "tags": data.get("tags", []),
    }


def _request(method: str, url: str, api_key: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-N8N-API-KEY": api_key,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"n8n API {method} {url} failed: HTTP {exc.code} {detail}") from exc


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python scripts/sync_n8n_workflow.py <workflow-json>", file=sys.stderr)
        return 2

    workflow_path = Path(sys.argv[1]).resolve()
    if not workflow_path.exists():
        print(f"Workflow file not found: {workflow_path}", file=sys.stderr)
        return 2

    api_url = os.environ.get("N8N_API_URL", "").rstrip("/")
    api_key = os.environ.get("N8N_API_KEY", "")
    workflow_id = os.environ.get("N8N_WORKFLOW_ID", "").strip()
    if not api_url or not api_key:
        print("Missing N8N_API_URL or N8N_API_KEY.", file=sys.stderr)
        return 2

    payload = _workflow_payload(workflow_path)
    if workflow_id:
        result = _request("PUT", f"{api_url}{API_PATH}/{workflow_id}", api_key, payload)
        print(f"Updated n8n workflow {workflow_id}: {result.get('name') or payload['name']}")
    else:
        result = _request("POST", f"{api_url}{API_PATH}", api_key, payload)
        print(f"Created n8n workflow {result.get('id')}: {result.get('name') or payload['name']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
