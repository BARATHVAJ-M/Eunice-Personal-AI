"""EUNICE Desktop Window Launcher.

Starts the local FastAPI backend in-process on a background thread and opens a
dedicated native desktop window via pywebview (Edge WebView2) when installed,
falling back cleanly to Microsoft Edge chromeless app mode (--app=URL) or the
system default browser on Windows.
"""
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

parent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

import uvicorn
from eunice.foundation.api.server import app
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger


def _wait_for_server(url: str, timeout_seconds: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as resp:
                if resp.status < 500:
                    return True
        except Exception:
            time.sleep(0.2)
    return False


def _find_edge_executable() -> str | None:
    candidates = [
        shutil.which("msedge"),
        os.path.join(os.environ.get("ProgramFiles(x86)", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
        os.path.join(os.environ.get("ProgramFiles", ""), "Microsoft", "Edge", "Application", "msedge.exe"),
    ]
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def launch_desktop() -> None:
    """Starts uvicorn (booting SystemLifecycle inside its event loop) and opens the desktop shell."""
    host = settings.server.host
    port = settings.server.port
    url = f"http://{host}:{port}"

    server = uvicorn.Server(
        uvicorn.Config(app, host=host, port=port, log_level="warning")
    )
    server_thread = threading.Thread(target=server.run, name="eunice-uvicorn", daemon=True)
    server_thread.start()

    if not _wait_for_server(f"{url}/api/health", timeout_seconds=15.0):
        logger.warning("Timed out waiting for EUNICE server readiness.")

    try:
        try:
            import webview  # type: ignore[import-not-found]

            logger.info(f"Opening EUNICE native WebView2 desktop window at {url}")
            webview.create_window(
                "EUNICE — Sovereign Local AI Workspace",
                url,
                width=1280,
                height=820,
                min_size=(840, 600),
                background_color="#0b0f0c",
            )
            webview.start()
            return
        except ImportError:
            pass

        edge_exe = _find_edge_executable()
        if edge_exe:
            logger.info(f"Opening EUNICE in Edge App Window (--app={url})")
            proc = subprocess.Popen([edge_exe, f"--app={url}", "--window-size=1280,820"])
            proc.wait()
            return

        logger.info(f"Opening EUNICE in default browser at {url}")
        webbrowser.open(url)
        try:
            while server_thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
    finally:
        server.should_exit = True
        server_thread.join(timeout=5.0)


if __name__ == "__main__":
    launch_desktop()
