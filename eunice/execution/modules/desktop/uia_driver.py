"""Windows UI Automation and input driver with lazy imports and safety guards."""
import contextlib
import importlib
import re
import shlex
import subprocess
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

import psutil

from .schemas import (
    ClickElementInput,
    InspectWindowInput,
    LaunchOrFocusInput,
    ListWindowsInput,
    PressHotkeyInput,
    TypeTextInput,
)

# Optional module-level hooks (lazy-populated on first use or patched in tests)
uiautomation: Any = None
pyautogui: Any = None

_KEEP_CONTROL_TYPES: FrozenSet[str] = frozenset({
    "Button",
    "Edit",
    "MenuItem",
    "TabItem",
    "CheckBox",
    "ComboBox",
    "ListItem",
    "Text",
    "Hyperlink",
    "Document",
})

_SHELL_META_CHARS = frozenset("&|;><`$\r\n\x00")

_KEY_PATTERN = re.compile(r"^[a-z0-9_+\-]+$")

_KEY_ALIASES: Dict[str, str] = {
    "control": "ctrl",
    "lctrl": "ctrl",
    "rctrl": "ctrl",
    "lcontrol": "ctrl",
    "rcontrol": "ctrl",
    "del": "delete",
    "lwin": "win",
    "rwin": "win",
    "winleft": "win",
    "winright": "win",
    "windows": "win",
    "super": "win",
    "command": "win",
    "lalt": "alt",
    "ralt": "alt",
    "lshift": "shift",
    "rshift": "shift",
    "return": "enter",
    "esc": "escape",
}

_BLOCKED_HOTKEY_COMBOS: Tuple[FrozenSet[str], ...] = (
    frozenset({"ctrl", "alt", "delete"}),
    frozenset({"win", "l"}),
    frozenset({"ctrl", "alt", "end"}),
)


def _get_uiautomation() -> Any:
    if uiautomation is not None:
        return uiautomation
    return importlib.import_module("uiautomation")


def _get_pyautogui() -> Any:
    if pyautogui is not None:
        return pyautogui
    return importlib.import_module("pyautogui")


def check_desktop_dependencies() -> Optional[str]:
    """Verifies optional desktop automation packages without crashing at import/boot."""
    missing: List[str] = []
    try:
        _get_uiautomation()
    except Exception:
        missing.append("uiautomation")

    try:
        _get_pyautogui()
    except Exception:
        missing.append("pyautogui")

    if missing:
        pkg_list = ", ".join(missing)
        return (
            f"Desktop automation dependencies are unavailable (missing: {pkg_list}). "
            "Install them in the EUNICE environment with: "
            "uv pip install uiautomation pyautogui"
        )
    return None


def _uia_context(uia_mod: Any):
    """Wraps UIA COM calls in UIAutomationInitializerInThread when available."""
    initializer = getattr(uia_mod, "UIAutomationInitializerInThread", None)
    if callable(initializer):
        ctx = initializer()
        if hasattr(ctx, "__enter__") and hasattr(ctx, "__exit__"):
            return ctx
    return contextlib.nullcontext()


def _normalize_control_type(raw_type: Any) -> str:
    if not isinstance(raw_type, str):
        return ""
    cleaned = raw_type.strip()
    if cleaned.endswith("Control") and len(cleaned) > len("Control"):
        return cleaned[:-len("Control")]
    return cleaned


def _safe_int(value: Any) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return 0


def _is_minimized(win: Any) -> bool:
    try:
        get_wp = getattr(win, "GetWindowPattern", None)
        if callable(get_wp):
            wp = get_wp()
            if wp is not None:
                state = getattr(wp, "WindowVisualState", None)
                if state is None:
                    state = getattr(wp, "CurrentWindowVisualState", None)
                return isinstance(state, int) and state == 2
    except Exception:
        pass
    return False


def _get_process_name(win: Any, pid: int) -> str:
    raw_proc = getattr(win, "ProcessName", None)
    if isinstance(raw_proc, str) and raw_proc.strip():
        return raw_proc.strip()
    if pid > 0:
        try:
            return psutil.Process(pid).name()
        except Exception:
            return ""
    return ""


def _iter_top_windows(uia_mod: Any) -> List[Any]:
    root = uia_mod.GetRootControl()
    if root is None:
        return []
    children = root.GetChildren() or []
    visible: List[Any] = []
    for win in children:
        raw_name = getattr(win, "Name", None)
        title = raw_name.strip() if isinstance(raw_name, str) else ""
        if not title:
            continue
        raw_handle = getattr(win, "NativeWindowHandle", None)
        if isinstance(raw_handle, int) and not isinstance(raw_handle, bool) and raw_handle == 0:
            continue
        is_offscreen = getattr(win, "IsOffscreen", None)
        if isinstance(is_offscreen, bool) and is_offscreen and not _is_minimized(win):
            continue
        visible.append(win)
    return visible


def _resolve_window(uia_mod: Any, window_title: str) -> Optional[Tuple[Any, str]]:
    query = window_title.strip()
    if not query:
        return None
    query_lower = query.lower()
    windows = _iter_top_windows(uia_mod)

    # 1. Exact case-insensitive title match
    for win in windows:
        title = win.Name.strip()
        if title.lower() == query_lower:
            return win, title

    # 2. Case-insensitive substring match
    for win in windows:
        title = win.Name.strip()
        if query_lower in title.lower():
            return win, title

    return None


def _focus_window(win: Any) -> None:
    try:
        get_wp = getattr(win, "GetWindowPattern", None)
        if callable(get_wp):
            wp = get_wp()
            if wp is not None:
                state = getattr(wp, "WindowVisualState", None)
                if state is None:
                    state = getattr(wp, "CurrentWindowVisualState", None)
                if isinstance(state, int) and state == 2:
                    set_state = getattr(wp, "SetWindowVisualState", None)
                    if callable(set_state):
                        set_state(0)
    except Exception:
        pass

    for method_name in ("Restore", "Show", "SwitchToThisWindow", "SetActive", "SetFocus"):
        fn = getattr(win, method_name, None)
        if callable(fn):
            try:
                fn()
            except Exception:
                continue


def _safe_children(ctrl: Any) -> List[Any]:
    get_children = getattr(ctrl, "GetChildren", None)
    if not callable(get_children):
        return []
    try:
        return list(get_children() or [])
    except Exception:
        return []


def _find_control(
    root_ctrl: Any,
    query: str,
    control_type: Optional[str] = None,
    max_depth: int = 8,
) -> Optional[Any]:
    q_clean = query.strip()
    if not q_clean:
        return None
    q_lower = q_clean.lower()
    target_type = _normalize_control_type(control_type).lower() if control_type else None

    best_ctrl: Optional[Any] = None
    best_score = 99
    visited: set[int] = set()
    stack: List[Tuple[Any, int]] = [(child, 1) for child in reversed(_safe_children(root_ctrl))]
    steps = 0

    while stack and steps < 3000:
        ctrl, depth = stack.pop()
        steps += 1
        ctrl_id = id(ctrl)
        if ctrl_id in visited:
            continue
        visited.add(ctrl_id)

        raw_name = getattr(ctrl, "Name", None)
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        raw_aid = getattr(ctrl, "AutomationId", None)
        auto_id = raw_aid.strip() if isinstance(raw_aid, str) else ""
        norm_type = _normalize_control_type(getattr(ctrl, "ControlTypeName", ""))

        type_ok = target_type is None or norm_type.lower() == target_type
        if type_ok:
            score: Optional[int] = None
            if name == q_clean or auto_id == q_clean:
                score = 0
            elif name.lower() == q_lower or auto_id.lower() == q_lower:
                score = 1
            elif q_lower in name.lower() or q_lower in auto_id.lower():
                score = 2

            if score is not None and score < best_score:
                best_score = score
                best_ctrl = ctrl
                if best_score == 0:
                    return best_ctrl

        if depth < max_depth:
            for child in reversed(_safe_children(ctrl)):
                stack.append((child, depth + 1))

    return best_ctrl


def _strip_outer_quotes(token: str) -> str:
    if len(token) >= 2 and (
        (token[0] == '"' and token[-1] == '"') or (token[0] == "'" and token[-1] == "'")
    ):
        return token[1:-1]
    return token


def _validate_no_shell_metachars(value: str, field_name: str) -> None:
    if any(ch in _SHELL_META_CHARS for ch in value):
        raise ValueError(
            f"Unsafe shell metacharacters are not allowed in '{field_name}'."
        )


def _split_windows_args(args: str) -> List[str]:
    tokens = shlex.split(args, posix=False)
    return [_strip_outer_quotes(tok) for tok in tokens if _strip_outer_quotes(tok)]


def _escape_sendkeys(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    parts: List[str] = []
    for ch in normalized:
        if ch == "{":
            parts.append("{{}")
        elif ch == "}":
            parts.append("{}}")
        elif ch == "\n":
            parts.append("{Enter}")
        elif ch == "\t":
            parts.append("{Tab}")
        else:
            parts.append(ch)
    return "".join(parts)


def list_windows(params: ListWindowsInput) -> Dict[str, Any]:
    """Enumerates visible top-level desktop windows."""
    uia = _get_uiautomation()
    filter_lower = params.filter_title.lower() if params.filter_title else None

    windows_out: List[Dict[str, Any]] = []
    with _uia_context(uia):
        for win in _iter_top_windows(uia):
            title = win.Name.strip()
            if filter_lower and filter_lower not in title.lower():
                continue
            pid = _safe_int(getattr(win, "ProcessId", 0))
            handle = _safe_int(getattr(win, "NativeWindowHandle", 0))
            windows_out.append({
                "title": title,
                "process": _get_process_name(win, pid),
                "pid": pid,
                "handle": handle,
            })
            if len(windows_out) >= params.limit:
                break

    return {
        "windows": windows_out,
        "count": len(windows_out),
    }


def _select_tail_elements(
    collected: List[Dict[str, Any]],
    max_elements: int,
) -> List[Dict[str, Any]]:
    """Selects up to max_elements preserving interactive inputs and bottom-most items."""
    if max_elements <= 0:
        return []
    if len(collected) <= max_elements:
        return [{**el, "index": idx} for idx, el in enumerate(collected)]

    interactive_cap = min(
        max(1, max_elements // 3),
        max_elements - 1 if max_elements >= 2 else max_elements,
    )

    reserved_indices: set[int] = set()

    # Reserve Edit controls first, then tail-most Button/ComboBox controls up to interactive_cap.
    for idx in range(len(collected) - 1, -1, -1):
        if len(reserved_indices) >= interactive_cap:
            break
        if collected[idx]["type"] == "Edit":
            reserved_indices.add(idx)

    for idx in range(len(collected) - 1, -1, -1):
        if len(reserved_indices) >= interactive_cap:
            break
        if idx not in reserved_indices and collected[idx]["type"] in ("Button", "ComboBox"):
            reserved_indices.add(idx)

    # Fill remaining slots with bottom-most non-interactive elements first,
    # falling back to any other non-reserved elements if needed to reach max_elements.
    interactive_types = ("Edit", "Button", "ComboBox")
    selected_indices: set[int] = set(reserved_indices)
    for idx in range(len(collected) - 1, -1, -1):
        if len(selected_indices) >= max_elements:
            break
        if idx not in selected_indices and collected[idx]["type"] not in interactive_types:
            selected_indices.add(idx)

    for idx in range(len(collected) - 1, -1, -1):
        if len(selected_indices) >= max_elements:
            break
        if idx not in selected_indices:
            selected_indices.add(idx)

    ordered_indices = sorted(selected_indices)
    return [
        {**collected[orig_idx], "index": new_idx}
        for new_idx, orig_idx in enumerate(ordered_indices)
    ]


def inspect_window(params: InspectWindowInput) -> Dict[str, Any]:
    """Traverses a window's UIA control tree with compact output limits."""
    uia = _get_uiautomation()

    with _uia_context(uia):
        resolved = _resolve_window(uia, params.window_title)
        if resolved is None:
            raise LookupError(f"Window matching '{params.window_title}' was not found.")
        win, matched_title = resolved

        elements: List[Dict[str, Any]] = []
        truncated = False
        visited: set[int] = set()
        stack: List[Tuple[Any, int]] = [(child, 1) for child in reversed(_safe_children(win))]
        if params.prioritize_tail:
            max_scan = max(params.max_elements * 5, 250)
            max_visited = max(max_scan * 10, 1500)
        else:
            max_scan = params.max_elements
            max_visited = max(params.max_elements * 25, 1000)
        steps = 0
        stopped_with_remaining = False

        while stack and steps < max_visited:
            ctrl, depth = stack.pop()
            steps += 1
            ctrl_id = id(ctrl)
            if ctrl_id in visited:
                continue
            visited.add(ctrl_id)

            norm_type = _normalize_control_type(getattr(ctrl, "ControlTypeName", ""))
            if norm_type in _KEEP_CONTROL_TYPES:
                if len(elements) >= max_scan:
                    if params.prioritize_tail:
                        stopped_with_remaining = True
                    else:
                        truncated = True
                    break
                raw_name = getattr(ctrl, "Name", None)
                raw_aid = getattr(ctrl, "AutomationId", None)
                elements.append({
                    "index": len(elements),
                    "type": norm_type,
                    "name": raw_name.strip() if isinstance(raw_name, str) else "",
                    "automation_id": raw_aid.strip() if isinstance(raw_aid, str) else "",
                })

            if depth < params.max_depth:
                for child in reversed(_safe_children(ctrl)):
                    stack.append((child, depth + 1))

        if params.prioritize_tail:
            if stack:
                stopped_with_remaining = True
            if len(elements) > params.max_elements:
                truncated = True
                elements = _select_tail_elements(elements, params.max_elements)
            else:
                truncated = stopped_with_remaining
                for idx, el in enumerate(elements):
                    el["index"] = idx

    return {
        "window_title": matched_title,
        "elements": elements,
        "truncated": truncated,
        "count": len(elements),
    }


def launch_or_focus(params: LaunchOrFocusInput) -> Dict[str, Any]:
    """Focuses a matching visible window or safely spawns a desktop application."""
    _validate_no_shell_metachars(params.app_or_title, "app_or_title")
    if params.args is not None:
        _validate_no_shell_metachars(params.args, "args")

    uia = _get_uiautomation()
    if params.args is None:
        with _uia_context(uia):
            resolved = _resolve_window(uia, params.app_or_title)
            if resolved is not None:
                win, matched_title = resolved
                _focus_window(win)
                pid = _safe_int(getattr(win, "ProcessId", 0))
                return {
                    "mode": "focused",
                    "app": matched_title,
                    "window_title": matched_title,
                    "pid": pid,
                }

    app_cmd = _strip_outer_quotes(params.app_or_title.strip())
    if not app_cmd:
        raise ValueError("'app_or_title' must not be empty.")

    cmd = [app_cmd]
    if params.args:
        cmd.extend(_split_windows_args(params.args))

    proc = subprocess.Popen(cmd, shell=False)
    return {
        "mode": "launched",
        "app": app_cmd,
        "pid": proc.pid,
    }


def click_element(params: ClickElementInput) -> Dict[str, Any]:
    """Locates a UI control inside a window and invokes or clicks it."""
    uia = _get_uiautomation()

    with _uia_context(uia):
        resolved = _resolve_window(uia, params.window_title)
        if resolved is None:
            raise LookupError(f"Window matching '{params.window_title}' was not found.")
        win, matched_title = resolved
        _focus_window(win)

        ctrl = _find_control(
            win,
            params.element_name,
            control_type=params.control_type,
        )
        if ctrl is None:
            raise LookupError(
                f"Element '{params.element_name}' was not found in window '{matched_title}'."
            )

        invoked = False
        get_invoke = getattr(ctrl, "GetInvokePattern", None)
        if callable(get_invoke):
            try:
                pattern = get_invoke()
                invoke_fn = getattr(pattern, "Invoke", None) if pattern is not None else None
                if callable(invoke_fn):
                    invoke_fn()
                    invoked = True
            except Exception:
                invoked = False

        if not invoked:
            click_fn = getattr(ctrl, "Click", None)
            if not callable(click_fn):
                raise RuntimeError(
                    f"Element '{params.element_name}' does not support Invoke or Click."
                )
            click_fn()

        raw_name = getattr(ctrl, "Name", None)
        ctrl_name = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else params.element_name
        ctrl_type = _normalize_control_type(getattr(ctrl, "ControlTypeName", ""))

    return {
        "window_title": matched_title,
        "element_name": ctrl_name,
        "control_type": ctrl_type,
        "clicked": True,
    }


def type_text(params: TypeTextInput) -> Dict[str, Any]:
    """Types text safely into an explicit window/element or current focus."""
    uia = _get_uiautomation()
    pg = _get_pyautogui()

    with _uia_context(uia):
        matched_title: Optional[str] = None
        target_win: Any = None

        if params.window_title is not None:
            resolved = _resolve_window(uia, params.window_title)
            if resolved is None:
                raise LookupError(f"Target window '{params.window_title}' was not found.")
            target_win, matched_title = resolved
            _focus_window(target_win)

        target_ctrl: Any = None
        if params.target_element is not None:
            search_root = target_win
            if search_root is None:
                get_fg = getattr(uia, "GetForegroundWindow", None)
                search_root = get_fg() if callable(get_fg) else None
            if search_root is None:
                raise LookupError(
                    f"Target element '{params.target_element}' could not be searched without an active window."
                )
            target_ctrl = _find_control(search_root, params.target_element)
            if target_ctrl is None:
                raise LookupError(
                    f"Target element '{params.target_element}' was not found."
                )
            set_focus = getattr(target_ctrl, "SetFocus", None)
            if callable(set_focus):
                try:
                    set_focus()
                except Exception:
                    pass
        else:
            get_focused = getattr(uia, "GetFocusedControl", None)
            if callable(get_focused):
                try:
                    target_ctrl = get_focused()
                except Exception:
                    target_ctrl = None

        used_value_pattern = False
        if target_ctrl is not None:
            get_vp = getattr(target_ctrl, "GetValuePattern", None)
            if callable(get_vp):
                try:
                    vp = get_vp()
                    if vp is not None and getattr(vp, "IsReadOnly", False) is not True:
                        set_val = getattr(vp, "SetValue", None)
                        if callable(set_val):
                            set_val(params.text)
                            used_value_pattern = True
                except Exception:
                    used_value_pattern = False

        if used_value_pattern:
            if params.press_enter:
                send_keys = getattr(uia, "SendKeys", None)
                if callable(send_keys):
                    send_keys("{Enter}")
                else:
                    pg.press("enter")
        else:
            send_keys = getattr(uia, "SendKeys", None)
            if callable(send_keys):
                payload = _escape_sendkeys(params.text)
                if params.press_enter:
                    payload += "{Enter}"
                if payload:
                    send_keys(payload)
            else:
                lines = params.text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
                for idx, line in enumerate(lines):
                    if line:
                        pg.write(line)
                    if idx < len(lines) - 1:
                        pg.press("enter")
                if params.press_enter:
                    pg.press("enter")

    return {
        "window_title": matched_title,
        "target_element": params.target_element,
        "chars": len(params.text),
        "pressed_enter": params.press_enter,
        "method": "ValuePattern" if used_value_pattern else "SendKeys",
    }


def _normalize_and_validate_hotkeys(keys: List[str]) -> List[str]:
    normalized: List[str] = []
    expanded: set[str] = set()

    for key in keys:
        raw = (key or "").strip().lower()
        if not raw or not _KEY_PATTERN.match(raw):
            raise ValueError(f"Invalid hotkey key '{key}'.")
        norm = _KEY_ALIASES.get(raw, raw)
        normalized.append(norm)

        if len(norm) > 1 and "+" in norm:
            for part in norm.split("+"):
                part_clean = part.strip()
                if part_clean:
                    expanded.add(_KEY_ALIASES.get(part_clean, part_clean))
        else:
            expanded.add(norm)

    norm_set = set(normalized)
    for blocked in _BLOCKED_HOTKEY_COMBOS:
        if blocked.issubset(norm_set) or blocked.issubset(expanded):
            raise PermissionError(
                f"Blocked dangerous hotkey combination: {'+'.join(normalized)}"
            )

    return normalized


def press_hotkey(params: PressHotkeyInput) -> Dict[str, Any]:
    """Validates and sends a safe keyboard hotkey combination."""
    normalized_keys = _normalize_and_validate_hotkeys(params.keys)
    uia = _get_uiautomation()
    pg = _get_pyautogui()

    matched_title: Optional[str] = None
    if params.window_title is not None:
        with _uia_context(uia):
            resolved = _resolve_window(uia, params.window_title)
            if resolved is None:
                raise LookupError(f"Target window '{params.window_title}' was not found.")
            win, matched_title = resolved
            _focus_window(win)

    pg.hotkey(*normalized_keys)
    return {
        "keys": normalized_keys,
        "window_title": matched_title,
        "sent": True,
    }
