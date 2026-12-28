"""Typed Pydantic input contracts for Desktop UIA and input actions."""
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


def _non_empty(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"'{field_name}' must not be empty.")
    return cleaned


def _optional_cleaned(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


class ListWindowsInput(BaseModel):
    """Input contract for enumerating visible top-level windows."""
    filter_title: Optional[str] = Field(
        default=None,
        description="Optional case-insensitive title substring filter.",
    )
    limit: int = Field(
        default=20,
        ge=1,
        le=50,
        description="Maximum number of windows to return.",
    )

    @field_validator("filter_title")
    @classmethod
    def clean_filter(cls, v: Optional[str]) -> Optional[str]:
        return _optional_cleaned(v)


class InspectWindowInput(BaseModel):
    """Input contract for compact UIA control-tree inspection."""
    window_title: str = Field(..., description="Window title (exact or case-insensitive substring).")
    max_depth: int = Field(default=4, ge=1, le=8, description="Maximum UIA tree depth to traverse.")
    max_elements: int = Field(default=50, ge=1, le=120, description="Maximum UI elements to return.")
    prioritize_tail: bool = Field(
        default=False,
        description="If true, keep interactive controls and bottom-most elements when truncating.",
    )

    @field_validator("window_title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return _non_empty(v, "window_title")


class LaunchOrFocusInput(BaseModel):
    """Input contract for focusing an existing window or launching a desktop application."""
    app_or_title: str = Field(..., description="Existing window title or executable/app name to launch.")
    args: Optional[str] = Field(default=None, description="Optional command-line arguments when launching.")

    @field_validator("app_or_title")
    @classmethod
    def validate_app(cls, v: str) -> str:
        return _non_empty(v, "app_or_title")

    @field_validator("args")
    @classmethod
    def clean_args(cls, v: Optional[str]) -> Optional[str]:
        return _optional_cleaned(v)


class ClickElementInput(BaseModel):
    """Input contract for clicking/invoking a UI control in a target window."""
    window_title: str = Field(..., description="Target window title (exact or substring).")
    element_name: str = Field(..., description="Control Name or AutomationId to click.")
    control_type: Optional[str] = Field(
        default=None,
        description="Optional UIA control type filter (e.g., 'Button', 'MenuItem', 'Edit').",
    )

    @field_validator("window_title", "element_name")
    @classmethod
    def validate_required_strings(cls, v: str, info) -> str:
        return _non_empty(v, info.field_name)

    @field_validator("control_type")
    @classmethod
    def clean_control_type(cls, v: Optional[str]) -> Optional[str]:
        return _optional_cleaned(v)


class TypeTextInput(BaseModel):
    """Input contract for typing text into a window or specific control."""
    text: str = Field(..., description="Text to type (supports newlines and Unicode).")
    window_title: Optional[str] = Field(
        default=None,
        description="Optional target window title to focus before typing.",
    )
    target_element: Optional[str] = Field(
        default=None,
        description="Optional control Name or AutomationId to target.",
    )
    press_enter: bool = Field(
        default=False,
        description="Whether to press Enter after typing the text.",
    )

    @field_validator("window_title", "target_element")
    @classmethod
    def clean_optional_targets(cls, v: Optional[str]) -> Optional[str]:
        return _optional_cleaned(v)


class PressHotkeyInput(BaseModel):
    """Input contract for pressing a keyboard shortcut combination."""
    keys: List[str] = Field(
        ...,
        min_length=1,
        max_length=5,
        description="Key names to press together (e.g., ['ctrl', 's']).",
    )
    window_title: Optional[str] = Field(
        default=None,
        description="Optional target window title to focus before sending the hotkey.",
    )

    @field_validator("keys")
    @classmethod
    def validate_keys(cls, v: List[str]) -> List[str]:
        cleaned: List[str] = []
        for item in v:
            token = item.strip().lower()
            if not token:
                raise ValueError("Each key in 'keys' must be a non-empty string.")
            cleaned.append(token)
        return cleaned

    @field_validator("window_title")
    @classmethod
    def clean_window_title(cls, v: Optional[str]) -> Optional[str]:
        return _optional_cleaned(v)
