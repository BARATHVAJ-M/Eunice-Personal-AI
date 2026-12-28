# ⚙️ Execution Module (Layer 6: 4-Module Universal Execution Architecture)
**Role:** The "hands and feet" of EUNICE. Executes validated actions across email, local OS, Windows desktop UI, and web/browser capabilities.

## Directory Layout

- `core/`: Shared execution contracts, registry, and loader.
  - `base.py`: `BaseAppConnector` (including `async close()`), `ActionSpec`, and `DeclarativeConnector`.
  - `registry.py`: `ConnectorRegistry` with canonical tool registration, invisible runtime alias resolution (`register_alias()`), canonical-only `list_all()`, and `async shutdown_all()`.
  - `loader.py`: Feature-gated `load_default_connectors()` registering the 4 canonical modules and legacy aliases (`system`, `filesystem`, `terminal` -> `os`).
- `driver.py`: Generic `ExecutionDriver` dispatching `StepAction` calls via `ConnectorRegistry` (transparently supporting canonical names and aliases).
- `modules/`: The 4 canonical built-in execution modules exposed in the AI tool menu:
  - `gmail/`: Direct Gmail OAuth2 API (`list_unread`, `search`, `get_email`, `create_draft`, `send_email`).
  - `os/`: Unified local-machine tool (`get_telemetry`, `list_processes`, `list_files`, `read_file`, `write_file`, `delete_file`, `run_command`) with `path_guard.py` protection for `.env`, `storage/secrets/`, drive roots, and OS system directories.
  - `desktop/`: Windows UI Automation + input automation (`list_windows`, `inspect_window`, `launch_or_focus`, `click_element`, `type_text`, `press_hotkey`) with compact tree bounds and hotkey/shell safety guards.
  - `web/`: Web search & scraping (`search`, `scrape_url`) plus interactive Playwright Chromium browsing (`browse_open`, `browse_act`, `browse_close`) with HTTP(S) + SSRF validation (`url_guard.py`).
- `mcp/`: Preserved Model Context Protocol extension placeholder. Intentionally **not** registered in `ConnectorRegistry` or injected into the 4-module AI tool menu.

## Legacy Aliases & Feature Flags

- **Runtime Aliases:** `"system"`, `"filesystem"`, and `"terminal"` resolve invisibly to `"os"` in `ConnectorRegistry.get()` so existing tasks, seeds, and `/health` telemetry remain backward-compatible, while `ConnectorRegistry.list_all()` emits only the 4 canonical modules (`gmail`, `os`, `desktop`, `web`).
- **Feature Flags (`foundation/config/settings.yaml` & `FeatureSettings`):**
  - `enable_gmail` (`EUNICE_ENABLE_GMAIL`)
  - `enable_os` (`EUNICE_ENABLE_OS`)
  - `enable_desktop` (`EUNICE_ENABLE_DESKTOP`)
  - `enable_web_search` (`EUNICE_ENABLE_WEB_SEARCH`)
  - `enable_browser` (`EUNICE_ENABLE_BROWSER`)

## Encapsulation Rules
- ALL local and external side effects happen inside `execution/modules/`.
- Actions are vetted by `core/safety/risk_evaluator.py` and `ExecutionDriver.get_action_risk()` before execution.
