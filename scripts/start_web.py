"""Start the local FastAPI app and open the browser when it is ready."""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
VENV_PYTHON = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
HOST = "127.0.0.1"
APP_MODULE = "backend.app:app"
HEALTH_PATH = "/api/health"
PREFERRED_PORTS = [8001] + list(range(8002, 8051))


def health_url(port: int) -> str:
    return f"http://{HOST}:{port}{HEALTH_PATH}"


def app_url(port: int) -> str:
    return f"http://{HOST}:{port}/"


def read_health(port: int) -> Optional[dict[str, Any]]:
    request = urllib.request.Request(health_url(port), headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=1.0) as response:
            body = response.read().decode("utf-8")
    except (urllib.error.URLError, TimeoutError, OSError):
        return None

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None

    return data if isinstance(data, dict) else None


def is_this_app_health(data: Optional[dict[str, Any]]) -> bool:
    return bool(
        data
        and data.get("status") == "ok"
        and isinstance(data.get("pipeline"), dict)
    )


def find_running_app() -> Optional[int]:
    for port in PREFERRED_PORTS:
        if is_this_app_health(read_health(port)):
            return port
    return None


def is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((HOST, port)) != 0


def choose_free_port() -> int:
    for port in PREFERRED_PORTS:
        if is_port_free(port):
            return port
    raise RuntimeError("No free local port found in 8001-8050.")


def browser_enabled() -> bool:
    value = os.environ.get("RED_BOOK_OPEN_BROWSER", "1").strip().lower()
    return value not in {"0", "false", "no", "off"}


def wait_until_ready(port: int, timeout_seconds: float = 45.0) -> bool:
    deadline = time.time() + timeout_seconds
    while time.time() < deadline:
        if is_this_app_health(read_health(port)):
            return True
        time.sleep(0.5)
    return False


def open_app(port: int) -> None:
    url = app_url(port)
    print(f"Opening {url}")
    if browser_enabled():
        webbrowser.open(url)
    else:
        print("Browser opening skipped because RED_BOOK_OPEN_BROWSER=0.")


def main() -> int:
    if not VENV_PYTHON.exists():
        print("Python virtual environment was not found:")
        print(f"  {VENV_PYTHON}")
        print("Create it and install dependencies first:")
        print("  python -m venv .venv")
        print("  .venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        return 1

    running_port = find_running_app()
    if running_port is not None:
        print(f"Red Book Generator is already running on port {running_port}.")
        open_app(running_port)
        return 0

    try:
        port = choose_free_port()
    except RuntimeError as exc:
        print(str(exc))
        return 1

    command = [
        str(VENV_PYTHON),
        "-m",
        "uvicorn",
        APP_MODULE,
        "--host",
        HOST,
        "--port",
        str(port),
        "--reload",
    ]

    print(f"Starting Red Book Generator on {app_url(port)}")
    process = subprocess.Popen(command, cwd=str(PROJECT_ROOT))

    try:
        if not wait_until_ready(port):
            print("The server did not become ready in time.")
            process.terminate()
            return 1

        open_app(port)
        print("Keep this window open while using the app. Press Ctrl+C to stop.")
        return process.wait()
    except KeyboardInterrupt:
        print("\nStopping server...")
        process.terminate()
        return 0


if __name__ == "__main__":
    sys.exit(main())
