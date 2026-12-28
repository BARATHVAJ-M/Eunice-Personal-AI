"""Public Facade (SoulService) for accessing and compiling THE SOUL."""
import threading
from typing import Any, Dict, Optional
from .compiler import SoulCompiler
from .schemas import PersonalityDials, UserProfile
from .store import ISoulStore, YamlSoulStore


class SoulService:
    """Single clean entrypoint for Soul prompts, TARS dials, and user profile."""

    def __init__(self, store: Optional[ISoulStore] = None, compiler: Optional[SoulCompiler] = None):
        self._store = store or YamlSoulStore()
        self._compiler = compiler or SoulCompiler()
        self._lock = threading.Lock()

    def build_chat_prompt(self, scratchpad_vars: Optional[Dict[str, Any]] = None) -> str:
        snapshot = self._store.load_snapshot()
        return self._compiler.compile_chat_prompt(snapshot, scratchpad_vars=scratchpad_vars)

    def build_planner_identity(self) -> str:
        snapshot = self._store.load_snapshot()
        return self._compiler.compile_planner_identity(snapshot)

    def build_planner_prompt(self, tool_menu_prompt: str) -> str:
        """Backward-compatible wrapper combining planner identity with tool contracts."""
        identity = self.build_planner_identity()
        return f"{identity}\n\n{tool_menu_prompt}" if tool_menu_prompt else identity

    def get_dials(self) -> PersonalityDials:
        return self._store.load_snapshot().dials

    def update_dials(self, **updates) -> PersonalityDials:
        with self._lock:
            current = self.get_dials()
            merged = {**current.model_dump(), **updates}
            validated = PersonalityDials.model_validate(merged)
            self._store.save_dials(validated)
            return validated

    def get_profile(self) -> UserProfile:
        return self._store.load_snapshot().user_profile

    def update_profile(self, **updates) -> UserProfile:
        with self._lock:
            current = self.get_profile()
            merged = {**current.model_dump(), **updates}
            validated = UserProfile.model_validate(merged)
            self._store.save_profile(validated)
            return validated


# Global DI singleton
soul_service = SoulService()
