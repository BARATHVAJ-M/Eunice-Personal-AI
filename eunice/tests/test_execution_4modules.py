"""Black-box acceptance and regression tests for the 4-module execution architecture."""
from __future__ import annotations

import http.server
from pathlib import Path
import socketserver
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
import httpx
import pytest

from eunice.core.context.token_budget import TokenBudgetManager
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.planning.decomposer import GoalDecomposer
from eunice.core.safety.risk_evaluator import RiskEvaluator
from eunice.core.schemas.contracts import RiskLevel, StepAction
from eunice.driver import DriverContainer, driver_container
from eunice.driver.contract_menu import ContractMenuBuilder
from eunice.execution import ExecutionDriver
from eunice.execution.core import (
    ConnectorRegistry,
    load_default_connectors,
)
from eunice.execution.core.base import BaseAppConnector
from eunice.execution.modules.desktop import DesktopConnector, uia_driver
from eunice.execution.modules.gmail import GmailConnector
from eunice.execution.modules.gmail.auth import GmailAuthenticator
from eunice.execution.modules.os import OSConnector
from eunice.execution.modules.os.path_guard import PathSecurityError, validate_safe_path
from eunice.execution.modules.web import WebConnector
from eunice.execution.modules.web import browser_session as browser_session_mod
from eunice.execution.modules.web import schemas as web_schemas_mod
from eunice.execution.modules.web.scraper import WebScraper
from eunice.execution.modules.web.url_guard import validate_public_http_url
from eunice.foundation.config import Settings, settings as global_settings
from eunice.models.prompt_builder import PromptBuilder
from eunice.models.router import RouteIntent, TrafficCopRouter

EUNICE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = EUNICE_DIR.parent
CANONICAL_MODULES = {"gmail", "os", "desktop", "web"}
LEGACY_OS_ALIASES = ("system", "filesystem", "terminal")


def _build_4module_registry(enable_browser: bool = True) -> ConnectorRegistry:
    reg = ConnectorRegistry()
    cfg = Settings()
    cfg.features.enable_gmail = True
    cfg.features.enable_os = True
    cfg.features.enable_desktop = True
    cfg.features.enable_web_search = True
    cfg.features.enable_browser = enable_browser
    load_default_connectors(reg, cfg)
    return reg


# ---------------------------------------------------------------------------
# 1. Dependencies & Module Structure
# ---------------------------------------------------------------------------

def test_required_dependencies_importable():
    import pyautogui
    import playwright
    from playwright.async_api import async_playwright
    import uiautomation

    assert uiautomation is not None
    assert pyautogui is not None
    assert playwright is not None
    assert callable(async_playwright)


def test_execution_layout_and_mcp_isolation():
    exec_dir = EUNICE_DIR / "execution"
    assert not (exec_dir / "connectors").exists(), (
        "Legacy execution/connectors directory must be removed after migration"
    )
    assert (exec_dir / "mcp").is_dir()
    assert (exec_dir / "mcp" / "__init__.py").is_file()

    reg = _build_4module_registry()
    listed_names = [item["name"] for item in reg.list_all()]
    assert len(listed_names) == 4
    assert set(listed_names) == CANONICAL_MODULES
    assert "mcp" not in listed_names
    for alias in LEGACY_OS_ALIASES:
        assert alias not in listed_names


def test_loader_and_alias_resolution():
    reg = ConnectorRegistry()
    cfg = Settings()
    cfg.features.enable_gmail = True
    cfg.features.enable_os = True
    cfg.features.enable_desktop = True
    cfg.features.enable_web_search = True
    cfg.features.enable_browser = True

    count = load_default_connectors(reg, cfg)
    assert count == 4
    # Idempotent re-load keeps count == 4
    assert load_default_connectors(reg, cfg) == 4

    os_connector = reg.get("os")
    assert os_connector is not None
    assert os_connector.name == "os"

    for variant in (
        "system",
        "SYSTEM",
        " filesystem ",
        "Terminal",
        "OS",
    ):
        resolved = reg.get(variant)
        assert resolved is os_connector, f"Alias '{variant}' failed to resolve to 'os'"


@pytest.mark.asyncio
async def test_execution_driver_dispatches_os_and_legacy_aliases():
    reg = _build_4module_registry()
    driver = ExecutionDriver(reg)

    assert set(driver.get_registered_tools()) == CANONICAL_MODULES

    for tool_alias in ("os", *LEGACY_OS_ALIASES):
        step = StepAction(
            tool_name=tool_alias,
            action="get_telemetry",
            parameters={"include_disk": False},
        )
        assert driver.get_action_risk(step) == RiskLevel.SAFE
        res = await driver.execute_action(step)
        assert res.success is True
        assert isinstance(res.output, dict)
        assert "cpu_percent" in res.output
        assert "memory" in res.output


def test_loader_feature_gating():
    reg = ConnectorRegistry()
    cfg = Settings()
    cfg.features.enable_gmail = False
    cfg.features.enable_os = True
    cfg.features.enable_desktop = False
    cfg.features.enable_web_search = False
    cfg.features.enable_browser = False

    count = load_default_connectors(reg, cfg)
    assert count == 1
    assert [item["name"] for item in reg.list_all()] == ["os"]
    assert reg.get("system") is not None
    assert reg.get("desktop") is None
    assert reg.get("web") is None
    assert reg.get("gmail") is None


# ---------------------------------------------------------------------------
# 2. Context Budget (4096 tokens)
# ---------------------------------------------------------------------------

def test_contract_menu_and_planning_prompt_fit_4096_budget():
    reg = _build_4module_registry(enable_browser=True)
    menu = ContractMenuBuilder(reg)
    prompt = menu.get_menu_prompt()

    for mod in CANONICAL_MODULES:
        assert f"[{mod}]" in prompt
    for excluded in ("mcp", *LEGACY_OS_ALIASES):
        assert f"[{excluded}]" not in prompt
        assert f'tool_name="{excluded}"' not in prompt

    custom_container = DriverContainer(reg)
    with patch("eunice.models.prompt_builder.driver_container", custom_container):
        messages = PromptBuilder.build_planning_messages(
            user_goal="Check my laptop CPU usage and unread emails, then open example.com",
            memory_context="Relevant fact: User prefers concise responses.",
            recent_history=[
                {"role": "user", "content": "Hi Eunice"},
                {"role": "assistant", "content": "Hello! How can I help?"},
            ],
        )

    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    system_content = messages[0]["content"]
    for mod in CANONICAL_MODULES:
        assert f"[{mod}]" in system_content
    for excluded in ("mcp", *LEGACY_OS_ALIASES):
        assert f"[{excluded}]" not in system_content

    ctx_window = global_settings.models.context_window
    assert ctx_window == 4096

    total_tokens = sum(TokenBudgetManager.estimate_tokens(m["content"]) for m in messages)
    # Must fit comfortably inside the 4096-token budget with room for model output
    assert total_tokens < ctx_window
    assert total_tokens <= int(ctx_window * 0.75)

    fitted = TrafficCopRouter.fit_messages(
        system_prompt=system_content,
        history=[],
        num_ctx=ctx_window,
    )
    assert fitted[0]["content"] == system_content


# ---------------------------------------------------------------------------
# 3. Module `os` & `path_guard.py`
# ---------------------------------------------------------------------------

def test_path_guard_eunice_root_independent_of_cwd(monkeypatch, tmp_path):
    from eunice.execution.modules.os import path_guard

    assert path_guard._EUNICE_ROOT.resolve() == EUNICE_DIR.resolve()

    protected_targets = [
        EUNICE_DIR / ".env",
        EUNICE_DIR / "storage" / "secrets",
        EUNICE_DIR / "storage" / "secrets" / "gmail_credentials.json",
        EUNICE_DIR / "storage" / "gmail_credentials.json",
        EUNICE_DIR / "storage" / "gmail_token.json",
    ]

    for cwd in (REPO_ROOT, EUNICE_DIR, tmp_path):
        monkeypatch.chdir(cwd)
        for target in protected_targets:
            with pytest.raises(PathSecurityError):
                validate_safe_path(str(target), write_access=False)
            with pytest.raises(PathSecurityError):
                validate_safe_path(str(target), write_access=True)

    # Relative path protection when CWD is EUNICE_DIR
    monkeypatch.chdir(EUNICE_DIR)
    for rel in (".env", "storage/secrets", "storage/gmail_credentials.json", "storage/gmail_token.json"):
        with pytest.raises(PathSecurityError):
            validate_safe_path(rel, write_access=False)


@pytest.mark.parametrize(
    "blocked_write_path",
    [
        r"C:\Windows",
        r"C:\Windows\System32\drivers\etc\hosts",
        r"C:\\",
        r"D:\\",
    ],
)
def test_path_guard_blocks_windows_system_and_drive_roots(blocked_write_path):
    with pytest.raises(PathSecurityError):
        validate_safe_path(blocked_write_path, write_access=True)


@pytest.mark.asyncio
async def test_os_connector_security_and_operations(monkeypatch, tmp_path):
    os_conn = OSConnector()

    # Protected read blocked regardless of CWD
    monkeypatch.chdir(REPO_ROOT)
    for secret_path in (
        EUNICE_DIR / ".env",
        EUNICE_DIR / "storage" / "secrets" / "gmail_token.json",
        EUNICE_DIR / "storage" / "gmail_credentials.json",
    ):
        res = await os_conn.execute("read_file", {"path": str(secret_path)})
        assert res.success is False
        assert "denied" in (res.error or "").lower() or "protected" in (res.error or "").lower()

    # Protected write blocked on C:\Windows and drive root
    for target in (r"C:\Windows\eunice_test.txt", r"C:\\"):
        res = await os_conn.execute(
            "write_file",
            {"path": target, "content": "nope", "overwrite": True},
        )
        assert res.success is False
        assert "denied" in (res.error or "").lower()

    # Safe roundtrip inside tmp_path
    sample_file = tmp_path / "note.txt"
    write_res = await os_conn.execute(
        "write_file",
        {"path": str(sample_file), "content": "hello eunice", "overwrite": True},
    )
    assert write_res.success is True
    assert write_res.output["bytes_written"] == len("hello eunice".encode("utf-8"))

    read_res = await os_conn.execute("read_file", {"path": str(sample_file)})
    assert read_res.success is True
    assert read_res.output["content"] == "hello eunice"

    list_res = await os_conn.execute("list_files", {"path": str(tmp_path)})
    assert list_res.success is True
    assert any(e["name"] == "note.txt" for e in list_res.output["entries"])

    del_res = await os_conn.execute("delete_file", {"path": str(sample_file)})
    assert del_res.success is True
    assert not sample_file.exists()

    # Telemetry and process listing
    tel_res = await os_conn.execute("get_telemetry", {"include_disk": False})
    assert tel_res.success is True
    assert "cpu_percent" in tel_res.output
    assert "memory" in tel_res.output

    proc_res = await os_conn.execute("list_processes", {"limit": 5, "sort_by": "memory"})
    assert proc_res.success is True
    assert "processes" in proc_res.output
    assert len(proc_res.output["processes"]) <= 5


# ---------------------------------------------------------------------------
# 4. Module `gmail`
# ---------------------------------------------------------------------------

def test_gmail_risk_levels_and_pre_execute_check(tmp_path):
    missing_creds = tmp_path / "missing_creds.json"
    missing_token = tmp_path / "missing_token.json"
    unconfigured_auth = GmailAuthenticator(
        credentials_path=str(missing_creds),
        token_path=str(missing_token),
    )
    gmail_unconf = GmailConnector(auth=unconfigured_auth)

    caps = {c["action"]: c["risk_level"] for c in gmail_unconf.get_capabilities()}
    assert caps == {
        "list_unread": RiskLevel.SAFE,
        "search": RiskLevel.SAFE,
        "get_email": RiskLevel.SAFE,
        "create_draft": RiskLevel.SAFE,
        "send_email": RiskLevel.CRITICAL,
    }
    err = gmail_unconf.pre_execute_check()
    assert err is not None
    assert "not configured" in err.lower()

    creds_file = tmp_path / "creds.json"
    creds_file.write_text('{"installed": {}}', encoding="utf-8")
    configured_auth = GmailAuthenticator(
        credentials_path=str(creds_file),
        token_path=str(missing_token),
    )
    gmail_conf = GmailConnector(auth=configured_auth)
    assert gmail_conf.pre_execute_check() is None


@pytest.mark.asyncio
async def test_gmail_execute_fails_cleanly_when_unconfigured(tmp_path):
    auth = GmailAuthenticator(
        credentials_path=str(tmp_path / "no_creds.json"),
        token_path=str(tmp_path / "no_token.json"),
    )
    conn = GmailConnector(auth=auth)
    res = await conn.execute("list_unread", {"limit": 3})
    assert res.success is False
    assert "not configured" in (res.error or "").lower()


# ---------------------------------------------------------------------------
# 5. Module `desktop`
# ---------------------------------------------------------------------------

def _make_fake_uia_and_pyautogui():
    btn_save = SimpleNamespace(
        Name="Save",
        AutomationId="btnSave",
        ControlTypeName="ButtonControl",
        GetChildren=lambda: [],
        GetInvokePattern=lambda: SimpleNamespace(Invoke=MagicMock()),
        Click=MagicMock(),
    )
    edit_box = SimpleNamespace(
        Name="Editor",
        AutomationId="txtEditor",
        ControlTypeName="EditControl",
        GetChildren=lambda: [],
        GetValuePattern=lambda: SimpleNamespace(IsReadOnly=False, SetValue=MagicMock()),
        SetFocus=MagicMock(),
    )
    extra_buttons = [
        SimpleNamespace(
            Name=f"Btn{i}",
            AutomationId=f"btn{i}",
            ControlTypeName="ButtonControl",
            GetChildren=lambda: [],
        )
        for i in range(10)
    ]
    fake_win = SimpleNamespace(
        Name="Untitled - Notepad",
        ProcessId=1234,
        ProcessName="notepad.exe",
        NativeWindowHandle=9999,
        IsOffscreen=False,
        GetChildren=lambda: [edit_box, btn_save, *extra_buttons],
        Restore=MagicMock(),
        SetFocus=MagicMock(),
    )
    fake_root = SimpleNamespace(GetChildren=lambda: [fake_win])
    fake_uia = SimpleNamespace(
        GetRootControl=lambda: fake_root,
        SendKeys=MagicMock(),
        GetForegroundWindow=lambda: fake_win,
        GetFocusedControl=lambda: edit_box,
    )
    fake_pg = SimpleNamespace(
        hotkey=MagicMock(),
        write=MagicMock(),
        press=MagicMock(),
    )
    return fake_uia, fake_pg, fake_win, btn_save, edit_box


def test_desktop_risk_levels_and_live_list_windows():
    desktop = DesktopConnector()
    caps = {c["action"]: c["risk_level"] for c in desktop.get_capabilities()}
    assert caps == {
        "list_windows": RiskLevel.SAFE,
        "inspect_window": RiskLevel.SAFE,
        "launch_or_focus": RiskLevel.ELEVATED,
        "click_element": RiskLevel.ELEVATED,
        "type_text": RiskLevel.ELEVATED,
        "press_hotkey": RiskLevel.ELEVATED,
    }
    assert desktop.pre_execute_check() is None


@pytest.mark.asyncio
async def test_desktop_live_list_windows_bounded():
    desktop = DesktopConnector()
    res = await desktop.execute("list_windows", {"limit": 5})
    assert res.success is True
    assert isinstance(res.output["windows"], list)
    assert res.output["count"] <= 5


@pytest.mark.asyncio
async def test_desktop_inspect_type_click_and_safety_guards(monkeypatch):
    fake_uia, fake_pg, _win, _btn, _edit = _make_fake_uia_and_pyautogui()
    monkeypatch.setattr(uia_driver, "_get_uiautomation", lambda: fake_uia)
    monkeypatch.setattr(uia_driver, "_get_pyautogui", lambda: fake_pg)

    desktop = DesktopConnector()

    # list_windows
    lw = await desktop.execute("list_windows", {"filter_title": "notepad", "limit": 5})
    assert lw.success is True
    assert lw.output["count"] == 1
    assert lw.output["windows"][0]["title"] == "Untitled - Notepad"

    # inspect_window respects max_elements compact limit
    iw = await desktop.execute(
        "inspect_window",
        {"window_title": "Notepad", "max_depth": 4, "max_elements": 4},
    )
    assert iw.success is True
    assert iw.output["count"] == 4
    assert iw.output["truncated"] is True

    # Explicit missing window fails loudly (never silently targets wrong window)
    missing_iw = await desktop.execute("inspect_window", {"window_title": "NonExistentWindowXYZ"})
    assert missing_iw.success is False
    assert "not found" in (missing_iw.error or "").lower()

    missing_type = await desktop.execute(
        "type_text",
        {"text": "hi", "window_title": "NonExistentWindowXYZ"},
    )
    assert missing_type.success is False
    assert "not found" in (missing_type.error or "").lower()

    missing_elem = await desktop.execute(
        "type_text",
        {"text": "hi", "window_title": "Notepad", "target_element": "GhostButton"},
    )
    assert missing_elem.success is False
    assert "not found" in (missing_elem.error or "").lower()

    # Valid click & type
    click_res = await desktop.execute(
        "click_element",
        {"window_title": "Notepad", "element_name": "Save", "control_type": "Button"},
    )
    assert click_res.success is True
    assert click_res.output["clicked"] is True

    type_res = await desktop.execute(
        "type_text",
        {"text": "Line1\nLine2", "window_title": "Notepad", "target_element": "Editor"},
    )
    assert type_res.success is True
    assert type_res.output["chars"] == len("Line1\nLine2")

    # Dangerous hotkeys blocked
    for combo in (
        ["ctrl", "alt", "del"],
        ["Control", "Alt", "Delete"],
        ["win", "l"],
        ["ctrl", "alt", "end"],
    ):
        hk_res = await desktop.execute("press_hotkey", {"keys": combo})
        assert hk_res.success is False
        assert "blocked" in (hk_res.error or "").lower()
    fake_pg.hotkey.assert_not_called()

    # Safe hotkey succeeds
    safe_hk = await desktop.execute("press_hotkey", {"keys": ["ctrl", "s"], "window_title": "Notepad"})
    assert safe_hk.success is True
    fake_pg.hotkey.assert_called_once_with("ctrl", "s")

    # Shell metacharacters rejected in launch_or_focus
    for bad_cmd in ("notepad.exe & calc.exe", "notepad.exe | whoami", "notepad.exe;dir"):
        bad_launch = await desktop.execute("launch_or_focus", {"app_or_title": bad_cmd})
        assert bad_launch.success is False
        assert "metacharacter" in (bad_launch.error or "").lower()

    bad_args = await desktop.execute(
        "launch_or_focus",
        {"app_or_title": "notepad.exe", "args": "foo.txt && calc.exe"},
    )
    assert bad_args.success is False
    assert "metacharacter" in (bad_args.error or "").lower()


@pytest.mark.asyncio
async def test_desktop_missing_dependency_graceful_degradation(monkeypatch):
    def _missing():
        raise ImportError("No module named 'uiautomation'")

    monkeypatch.setattr(uia_driver, "_get_uiautomation", _missing)
    desktop = DesktopConnector()

    msg = desktop.pre_execute_check()
    assert msg is not None
    assert "uiautomation" in msg.lower()

    res = await desktop.execute("list_windows", {})
    assert res.success is False
    assert "uiautomation" in (res.error or "").lower()


# ---------------------------------------------------------------------------
# 6. Module `web` (SSRF guards + real Playwright Chromium end-to-end)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "blocked_url",
    [
        "file:///etc/passwd",
        "file:///C:/Windows/win.ini",
        "javascript:alert(1)",
        "ftp://example.com/resource",
        "http://localhost/",
        "http://localhost./",
        "https://sub.localhost/admin",
        "http://127.0.0.1/",
        "http://127.0.0.1:8000/api/health",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://10.0.0.1/",
        "http://192.168.1.1/",
    ],
)
@pytest.mark.asyncio
async def test_web_ssrf_and_scheme_blocking(blocked_url):
    with pytest.raises(ValueError):
        validate_public_http_url(blocked_url)

    web = WebConnector(enable_search=True, enable_browser=True)
    try:
        scrape_res = await web.execute("scrape_url", {"url": blocked_url})
        assert scrape_res.success is False

        browse_res = await web.execute("browse_open", {"url": blocked_url})
        assert browse_res.success is False
    finally:
        await web.close()


@pytest.mark.asyncio
async def test_web_scraper_blocks_redirect_ssrf():
    def _handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "http://93.184.216.34/start":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})
        return httpx.Response(200, text="<html><body>should not reach</body></html>")

    transport = httpx.MockTransport(_handler)
    real_async_client = httpx.AsyncClient

    def _patched_client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_async_client(*args, **kwargs)

    web = WebConnector(enable_search=True, enable_browser=False)
    with patch("eunice.execution.modules.web.scraper.httpx.AsyncClient", side_effect=_patched_client):
        with pytest.raises(ValueError):
            await WebScraper.fetch_clean_text("http://93.184.216.34/start")

        res = await web.execute("scrape_url", {"url": "http://93.184.216.34/start"})
        assert res.success is False
        assert "blocked" in (res.error or "").lower()


@pytest.mark.asyncio
async def test_web_playwright_browser_end_to_end_and_shutdown(monkeypatch, tmp_path):
    # Serve deterministic HTML locally for headless Chromium testing
    (tmp_path / "index.html").write_text(
        """<!doctype html>
<html>
  <head><title>EUNICE Test Page</title></head>
  <body>
    <h1>Welcome Form</h1>
    <form action="/result.html" method="get">
      <input id="nameInput" name="q" placeholder="Enter query" type="text" />
      <button id="goBtn" type="submit">Submit</button>
    </form>
  </body>
</html>""",
        encoding="utf-8",
    )
    (tmp_path / "result.html").write_text(
        """<!doctype html>
<html>
  <head><title>EUNICE Result</title></head>
  <body>
    <p id="status">Submitted successfully</p>
    <a href="/index.html">Back Home</a>
  </body>
</html>""",
        encoding="utf-8",
    )

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(tmp_path), **kwargs)

        def log_message(self, format, *args):
            pass

    with socketserver.TCPServer(("127.0.0.1", 0), _QuietHandler) as httpd:
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()

        base_url = f"http://127.0.0.1:{port}"
        orig_validate = validate_public_http_url

        def _allow_test_server_only(raw_url: str) -> str:
            if raw_url.startswith(base_url):
                return raw_url
            return orig_validate(raw_url)

        monkeypatch.setattr(browser_session_mod, "validate_public_http_url", _allow_test_server_only)
        monkeypatch.setattr(web_schemas_mod, "validate_public_http_url", _allow_test_server_only)

        reg = ConnectorRegistry()
        web = WebConnector(enable_search=True, enable_browser=True)
        reg.register(web)

        try:
            open_res = await web.execute("browse_open", {"url": f"{base_url}/index.html"})
            assert open_res.success is True, f"browse_open failed: {open_res.error}"
            assert open_res.output["title"] == "EUNICE Test Page"
            assert any("input[text]" in el for el in open_res.output["elements"])
            assert any("button" in el for el in open_res.output["elements"])

            fill_res = await web.execute(
                "browse_act",
                {"action": "fill", "target": "0", "value": "hello chromium"},
            )
            assert fill_res.success is True

            click_res = await web.execute(
                "browse_act",
                {"action": "click", "target": "1"},
            )
            assert click_res.success is True
            assert click_res.output["title"] == "EUNICE Result"
            assert "Submitted successfully" in click_res.output["text"]

            # Still blocks SSRF to non-test loopback targets inside browser_session
            ssrf_res = await web.execute("browse_open", {"url": "http://169.254.169.254/latest/meta-data/"})
            assert ssrf_res.success is False

            close_res = await web.execute("browse_close", {})
            assert close_res.success is True
            assert close_res.output == {"closed": True}

            # Re-open and verify ConnectorRegistry.shutdown_all() cleanly closes session
            reopen_res = await web.execute("browse_open", {"url": f"{base_url}/index.html"})
            assert reopen_res.success is True
            assert web.browser_session._browser is not None

            await reg.shutdown_all()
            assert web.browser_session._browser is None
            assert web.browser_session._page is None
        finally:
            await reg.shutdown_all()
            httpd.shutdown()


@pytest.mark.asyncio
async def test_registry_shutdown_all_isolates_connector_errors():
    class _FailingConnector(BaseAppConnector):
        @property
        def name(self) -> str:
            return "failing"

        @property
        def description(self) -> str:
            return "fails on close"

        def get_capabilities(self):
            return []

        async def execute(self, action, parameters):
            raise NotImplementedError

        async def close(self):
            raise RuntimeError("boom")

    class _HealthyConnector(BaseAppConnector):
        def __init__(self):
            self.closed = False

        @property
        def name(self) -> str:
            return "healthy"

        @property
        def description(self) -> str:
            return "closes cleanly"

        def get_capabilities(self):
            return []

        async def execute(self, action, parameters):
            raise NotImplementedError

        async def close(self):
            self.closed = True

    reg = ConnectorRegistry()
    healthy = _HealthyConnector()
    reg.register(_FailingConnector())
    reg.register(healthy)

    await reg.shutdown_all()
    assert healthy.closed is True


# ---------------------------------------------------------------------------
# 7. Cross-Layer & /api/health Boot
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("tool_name", "action", "expected_risk"),
    [
        ("os", "get_telemetry", RiskLevel.SAFE),
        ("os", "list_processes", RiskLevel.SAFE),
        ("os", "list_files", RiskLevel.SAFE),
        ("os", "read_file", RiskLevel.SAFE),
        ("os", "write_file", RiskLevel.ELEVATED),
        ("os", "run_command", RiskLevel.ELEVATED),
        ("os", "delete_file", RiskLevel.CRITICAL),
        ("system", "get_telemetry", RiskLevel.SAFE),
        ("filesystem", "write_file", RiskLevel.ELEVATED),
        ("terminal", "run_command", RiskLevel.ELEVATED),
        ("desktop", "list_windows", RiskLevel.SAFE),
        ("desktop", "inspect_window", RiskLevel.SAFE),
        ("desktop", "launch_or_focus", RiskLevel.ELEVATED),
        ("desktop", "click_element", RiskLevel.ELEVATED),
        ("desktop", "type_text", RiskLevel.ELEVATED),
        ("desktop", "press_hotkey", RiskLevel.ELEVATED),
        ("web", "search", RiskLevel.SAFE),
        ("web", "scrape_url", RiskLevel.ELEVATED),
        ("web", "browse_open", RiskLevel.ELEVATED),
        ("web", "browse_act", RiskLevel.ELEVATED),
        ("web", "browse_close", RiskLevel.SAFE),
        ("gmail", "list_unread", RiskLevel.SAFE),
        ("gmail", "search", RiskLevel.SAFE),
        ("gmail", "get_email", RiskLevel.SAFE),
        ("gmail", "create_draft", RiskLevel.SAFE),
        ("gmail", "send_email", RiskLevel.CRITICAL),
    ],
)
def test_cross_layer_risk_levels_across_4_modules(tool_name, action, expected_risk):
    reg = _build_4module_registry(enable_browser=True)
    driver = ExecutionDriver(reg)
    step = StepAction(tool_name=tool_name, action=action, parameters={})

    declared = driver.get_action_risk(step)
    assert declared == expected_risk

    strictest = CognitiveOrchestrator.evaluate_step_risk(step, driver)
    if tool_name == "gmail" and action == "create_draft":
        # RiskEvaluator flags 'create' substring as ELEVATED; strictest >= declared SAFE
        assert RiskEvaluator.evaluate(step) == RiskLevel.ELEVATED
        assert strictest == RiskLevel.ELEVATED
    elif tool_name == "gmail" and action == "send_email":
        # GmailConnector declares send_email CRITICAL; CognitiveOrchestrator takes strictest
        assert strictest == RiskLevel.CRITICAL
    else:
        assert RiskEvaluator.evaluate(step) == expected_risk
        assert strictest == expected_risk


def test_risk_evaluator_critical_patterns_escalate_os_run_command():
    destructive = StepAction(
        tool_name="os",
        action="run_command",
        parameters={"command": "Remove-Item -Path C:\\temp\\foo -Recurse -Force"},
    )
    assert RiskEvaluator.evaluate(destructive) == RiskLevel.CRITICAL


def test_decomposer_fallback_defaults_to_os_and_router_classifies_desktop_browser():
    plan_data = {
        "steps": [
            {
                "description": "Fallback step without tool_name",
                "action": {"action": "get_telemetry", "parameters": {}},
                "risk_level": "SAFE",
            }
        ]
    }
    task = GoalDecomposer.parse_plan_dict(
        plan_data=plan_data,
        conversation_id="conv-1",
        user_goal="Check telemetry",
        model_name="qwen3.5:4b",
    )
    assert len(task.steps) == 1
    assert task.steps[0].action.tool_name == "os"

    for goal in (
        "Open notepad and type hello",
        "Focus the browser window",
        "Click the submit button",
        "Press hotkey ctrl+s",
        "Browse https://example.com and click login",
    ):
        assert TrafficCopRouter.decide_route(goal).intent == RouteIntent.CHAT
        task_decision = TrafficCopRouter.decide_route(f"task: {goal}")
        assert task_decision.intent == RouteIntent.TASK, f"Expected TASK for 'task: {goal}', got {task_decision.intent}"


def test_system_lifecycle_boot_and_health_endpoint(monkeypatch, tmp_path):
    from eunice.execution.core.registry import connector_registry
    from eunice.foundation.api.server import app
    from eunice.foundation.bootstrap.runtime import app_runtime
    from eunice.storage import db_factory

    # Snapshot registry state so test does not leak connectors across tests
    saved_connectors = dict(connector_registry._connectors)
    saved_aliases = dict(connector_registry._aliases)
    saved_pending_url = db_factory._pending_url

    connector_registry._connectors.clear()
    connector_registry._aliases.clear()

    temp_db = tmp_path / "test_eunice_boot.db"
    db_url = f"sqlite:///{temp_db.as_posix()}"
    db_factory.disconnect_all()
    db_factory._pending_url = db_url

    monkeypatch.setattr(global_settings.database, "url", db_url)
    monkeypatch.setattr(global_settings.scheduler, "enabled", False)
    monkeypatch.setattr(global_settings.features, "enable_canva_mcp", False)

    try:
        with (
            patch("eunice.foundation.bootstrap.preflight.PreflightChecker.check_ollama", AsyncMock(return_value=False)),
            patch("eunice.models.ollama_client.OllamaClient.is_healthy", AsyncMock(return_value=False)),
        ):
            with TestClient(app) as client:
                assert app_runtime.booted is True
                assert len(connector_registry.list_all()) == 4
                assert {c["name"] for c in connector_registry.list_all()} == CANONICAL_MODULES
                # Legacy alias still resolves through global driver_container
                assert driver_container.registry.get("system") is driver_container.registry.get("os")

                resp = client.get("/api/health")
                assert resp.status_code == 200
                data = resp.json()
                assert data["status"] == "ok"
                assert data["db_dialect"] == "sqlite"
                assert isinstance(data["telemetry"], dict)
                assert "cpu_percent" in data["telemetry"]
                assert "memory" in data["telemetry"]

            # After TestClient exit, SystemLifecycle.shutdown() must have reset runtime
            assert app_runtime.booted is False
    finally:
        db_factory.disconnect_all()
        db_factory._pending_url = saved_pending_url
        connector_registry._connectors = saved_connectors
        connector_registry._aliases = saved_aliases
