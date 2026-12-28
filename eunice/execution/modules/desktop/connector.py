"""Desktop App Connector using shared DeclarativeConnector engine."""
from typing import Optional

from eunice.core.schemas.contracts import RiskLevel
from eunice.execution.core.base import ActionSpec, DeclarativeConnector
from . import uia_driver
from .schemas import (
    ClickElementInput,
    InspectWindowInput,
    LaunchOrFocusInput,
    ListWindowsInput,
    PressHotkeyInput,
    TypeTextInput,
)


class DesktopConnector(DeclarativeConnector):
    """Windows desktop UI Automation and safe input automation connector."""

    def __init__(self):
        super().__init__({
            "list_windows": ActionSpec(
                schema=ListWindowsInput,
                handler=uia_driver.list_windows,
                risk_level=RiskLevel.SAFE,
                description="Lists visible top-level windows with title, process, PID, and handle.",
                is_async=False,
            ),
            "inspect_window": ActionSpec(
                schema=InspectWindowInput,
                handler=uia_driver.inspect_window,
                risk_level=RiskLevel.SAFE,
                description="Inspects a window's interactive UI controls in a compact bounded tree.",
                is_async=False,
            ),
            "launch_or_focus": ActionSpec(
                schema=LaunchOrFocusInput,
                handler=uia_driver.launch_or_focus,
                risk_level=RiskLevel.ELEVATED,
                description="Focuses a matching open window or safely launches a desktop application.",
                is_async=False,
            ),
            "click_element": ActionSpec(
                schema=ClickElementInput,
                handler=uia_driver.click_element,
                risk_level=RiskLevel.ELEVATED,
                description="Finds and clicks/invokes a UI control in a target window.",
                is_async=False,
            ),
            "type_text": ActionSpec(
                schema=TypeTextInput,
                handler=uia_driver.type_text,
                risk_level=RiskLevel.ELEVATED,
                description="Safely enters text (supporting newlines and Unicode) into a target window/element.",
                is_async=False,
            ),
            "press_hotkey": ActionSpec(
                schema=PressHotkeyInput,
                handler=uia_driver.press_hotkey,
                risk_level=RiskLevel.ELEVATED,
                description="Sends a validated keyboard shortcut combination.",
                is_async=False,
            ),
        })

    @property
    def name(self) -> str:
        return "desktop"

    @property
    def description(self) -> str:
        return (
            "Automates Windows desktop apps: list/inspect windows, launch or focus apps, "
            "click UI elements, type text, and press hotkeys."
        )

    def pre_execute_check(self) -> Optional[str]:
        return uia_driver.check_desktop_dependencies()

    def format_error(self, exc: Exception) -> str:
        return f"Desktop Automation Error: {exc}"
