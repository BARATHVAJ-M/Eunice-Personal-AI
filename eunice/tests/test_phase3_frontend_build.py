"""Phase 3 verification tests: React+TypeScript+Vite build, FastAPI ui-dist serving, and desktop launcher."""
from pathlib import Path
from fastapi.testclient import TestClient

from eunice.foundation.api.server import app

EUNICE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_SRC = EUNICE_DIR / "frontend" / "src"
UI_DIST_DIR = EUNICE_DIR / "ui-dist"


def test_ui_dist_react_bundle_built_and_offline_clean():
    index_html = UI_DIST_DIR / "index.html"
    assert index_html.is_file(), "ui-dist/index.html missing; run npm run build in eunice/frontend"
    html_text = index_html.read_text(encoding="utf-8")
    assert '<div id="root"></div>' in html_text
    assert "/assets/" in html_text
    # Ensure zero external CDN font requests (100% offline workspace guarantee)
    assert "fonts.googleapis.com" not in html_text
    assert "fonts.gstatic.com" not in html_text

    assets_dir = UI_DIST_DIR / "assets"
    js_files = list(assets_dir.glob("*.js"))
    css_files = list(assets_dir.glob("*.css"))
    assert len(js_files) >= 1
    assert len(css_files) >= 1


def test_fastapi_serves_react_ui_dist_at_root():
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    assert '<div id="root"></div>' in resp.text
    assert "/assets/" in resp.text


def test_react_frontend_preserves_security_and_task_routing_contracts():
    api_ts = (FRONTEND_SRC / "services" / "api.ts").read_text(encoding="utf-8")
    approval_tsx = (FRONTEND_SRC / "components" / "ApprovalModal.tsx").read_text(encoding="utf-8")

    # Strict explicit "task" keyword routing in Auto mode
    assert "EXPLICIT_TASK_RE" in api_ts
    assert "grant_task_lease" in api_ts
    assert "lease_duration_seconds" in api_ts

    # Critical actions and schedule previews cannot opt into auto-approve leases
    assert "approval-lease-wrap" in approval_tsx
    assert "approval-lease-checkbox" in approval_tsx
    assert "isCritical" in approval_tsx
    assert "sched-preview-" in approval_tsx


def test_desktop_app_launcher_imports_cleanly():
    import eunice.desktop_app as desktop_app

    assert callable(desktop_app.launch_desktop)
