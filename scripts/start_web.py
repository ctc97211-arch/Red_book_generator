"""One-click launcher: start the FastAPI app and open the browser."""

import json
import os
import shutil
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
VENV_DIR = PROJECT_ROOT / ".venv"
HOST = "127.0.0.1"
APP_MODULE = "backend.app:app"
HEALTH_PATH = "/api/health"
REQUIREMENTS_FILE = PROJECT_ROOT / "requirements.txt"
PORT_START = 8000
PORT_END = 8050


def preferred_ports() -> list[int]:
    configured_port = os.environ.get("RED_BOOK_PORT", str(PORT_START)).strip()
    try:
        first_port = int(configured_port)
    except ValueError:
        first_port = PORT_START

    fallback_ports = [port for port in range(PORT_START, PORT_END + 1) if port != first_port]
    return [first_port] + fallback_ports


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
    for port in preferred_ports():
        if is_this_app_health(read_health(port)):
            return port
    return None


def is_port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((HOST, port)) != 0


def choose_free_port() -> int:
    for port in preferred_ports():
        if is_port_free(port):
            return port
    raise RuntimeError(f"No free local port found in {PORT_START}-{PORT_END}.")


def venv_python_path() -> Path:
    if os.name == "nt":
        return VENV_DIR / "Scripts" / "python.exe"
    return VENV_DIR / "bin" / "python"


def find_system_python() -> Optional[str]:
    candidates = [sys.executable, shutil.which("python3"), shutil.which("python")]
    for candidate in candidates:
        if candidate:
            return str(candidate)
    return None


def run_setup_step(command: list[str], description: str) -> bool:
    print(description)
    try:
        subprocess.run(command, cwd=str(PROJECT_ROOT), check=True)
    except subprocess.CalledProcessError as exc:
        print(f"Step failed with exit code {exc.returncode}.")
        return False
    return True


def ensure_virtualenv() -> Optional[Path]:
    python_path = venv_python_path()
    if python_path.exists():
        return python_path

    system_python = find_system_python()
    if not system_python:
        print("Python was not found. Please install Python 3.9+ first.")
        return None

    ok = run_setup_step(
        [system_python, "-m", "venv", str(VENV_DIR)],
        "Virtual environment was not found. Creating .venv ...",
    )
    if not ok:
        return None

    if not python_path.exists():
        print(f"Virtual environment was created, but Python was not found at {python_path}.")
        return None
    return python_path


def has_runtime_dependencies(python_path: Path) -> bool:
    command = [str(python_path), "-c", "import fastapi, uvicorn"]
    result = subprocess.run(command, cwd=str(PROJECT_ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode == 0


def ensure_dependencies(python_path: Path) -> bool:
    if has_runtime_dependencies(python_path):
        return True

    if not REQUIREMENTS_FILE.exists():
        print(f"requirements.txt was not found at {REQUIREMENTS_FILE}.")
        return False

    return run_setup_step(
        [str(python_path), "-m", "pip", "install", "-r", str(REQUIREMENTS_FILE)],
        "Installing project dependencies from requirements.txt ...",
    )


def browser_enabled() -> bool:
    value = os.environ.get("RED_BOOK_OPEN_BROWSER", "1").strip().lower()
    return value not in {"0", "false", "no", "off"}


def reload_enabled() -> bool:
    value = os.environ.get("RED_BOOK_RELOAD", "0").strip().lower()
    return value in {"1", "true", "yes", "on"}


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
    python_path = ensure_virtualenv()
    if python_path is None:
        return 1

    if not ensure_dependencies(python_path):
        print("Dependency setup failed. Please check the error above and try again.")
        return 1

    running_port = find_running_app()
    if running_port is not None:
        print("=" * 56)
        print(f"⚠️  检测到已有一个服务在端口 {running_port} 上运行。")
        print("    本次只是重新打开浏览器，并没有重启后端。")
        print("    → 后端代码（backend/*.py）和 .env 的改动【未生效】。")
        print("    如果你刚改过后端或 .env，请先关掉正在运行的那个窗口")
        print("    （在它里面按 Ctrl+C，或直接关闭该终端），再重新运行本脚本。")
        print("=" * 56)
        open_app(running_port)
        return 0

    try:
        port = choose_free_port()
    except RuntimeError as exc:
        print(str(exc))
        return 1

    command = [
        str(python_path),
        "-m",
        "uvicorn",
        APP_MODULE,
        "--host",
        HOST,
        "--port",
        str(port),
    ]
    if reload_enabled():
        command.append("--reload")

    print(f"Starting Red Book Generator on {app_url(port)}")
    process = subprocess.Popen(command, cwd=str(PROJECT_ROOT))

    try:
        if not wait_until_ready(port):
            if process.poll() is not None:
                print(f"The server stopped early with exit code {process.returncode}.")
                return process.returncode or 1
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
