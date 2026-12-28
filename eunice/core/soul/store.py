"""Soul storage abstraction (ISoulStore) and YAML/Markdown file implementation."""
from abc import ABC, abstractmethod
import os
import tempfile
from typing import Any, Dict, Optional, Tuple
import yaml

from eunice.foundation.utils.logger import logger
from .schemas import PersonalityDials, SoulSnapshot, UserProfile


class ISoulStore(ABC):
    """Dependency Injection port for loading and saving Soul state."""

    @abstractmethod
    def load_snapshot(self) -> SoulSnapshot:
        """Loads identity, personality dials, and user profile."""
        pass

    @abstractmethod
    def save_dials(self, dials: PersonalityDials) -> None:
        """Persists updated personality dials."""
        pass

    @abstractmethod
    def save_profile(self, profile: UserProfile) -> None:
        """Persists updated user profile."""
        pass


class YamlSoulStore(ISoulStore):
    """Reads/writes identity.md, personality.yaml, and user_profile.yaml atomically with mtime cache."""

    def __init__(self, soul_dir: Optional[str] = None):
        self.soul_dir = soul_dir or os.path.dirname(os.path.abspath(__file__))
        self.identity_path = os.path.join(self.soul_dir, "identity.md")
        self.personality_path = os.path.join(self.soul_dir, "personality.yaml")
        self.profile_path = os.path.join(self.soul_dir, "user_profile.yaml")
        self._cached_mtimes: Optional[Tuple[float, float, float]] = None
        self._cached_snapshot: Optional[SoulSnapshot] = None

    def _current_mtimes(self) -> Tuple[float, float, float]:
        def _mtime(path: str) -> float:
            try:
                return os.path.getmtime(path)
            except OSError:
                return -1.0

        return (
            _mtime(self.identity_path),
            _mtime(self.personality_path),
            _mtime(self.profile_path),
        )

    def _read_identity(self) -> str:
        if not os.path.exists(self.identity_path):
            return "You are EUNICE, a local-first AI assistant on Windows."
        with open(self.identity_path, "r", encoding="utf-8") as f:
            return f.read().strip()

    def _read_yaml_dict(self, path: str) -> Dict[str, Any]:
        if not os.path.exists(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
            return loaded if isinstance(loaded, dict) else {}
        except yaml.YAMLError as exc:
            logger.warning(f"Malformed Soul YAML at '{path}'; using defaults: {exc}")
            return {}

    def _atomic_write_yaml(self, path: str, payload: Dict[str, Any]) -> None:
        os.makedirs(self.soul_dir, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=self.soul_dir, suffix=".tmp", prefix=".soul_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                yaml.safe_dump(payload, f, sort_keys=False)
            os.replace(tmp_path, path)
            self._cached_mtimes = None
            self._cached_snapshot = None
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise

    def load_snapshot(self) -> SoulSnapshot:
        mtimes = self._current_mtimes()
        if self._cached_snapshot is not None and self._cached_mtimes == mtimes:
            return self._cached_snapshot

        identity_text = self._read_identity()
        personality_raw = self._read_yaml_dict(self.personality_path)
        raw_dials = personality_raw.get("dials")
        dials_data = raw_dials if isinstance(raw_dials, dict) else personality_raw
        profile_raw = self._read_yaml_dict(self.profile_path)

        snapshot = SoulSnapshot(
            identity_text=identity_text,
            dials=PersonalityDials(**dials_data),
            user_profile=UserProfile(**profile_raw),
        )
        self._cached_mtimes = mtimes
        self._cached_snapshot = snapshot
        return snapshot

    def save_dials(self, dials: PersonalityDials) -> None:
        self._atomic_write_yaml(self.personality_path, {"dials": dials.model_dump()})

    def save_profile(self, profile: UserProfile) -> None:
        self._atomic_write_yaml(self.profile_path, profile.model_dump())
