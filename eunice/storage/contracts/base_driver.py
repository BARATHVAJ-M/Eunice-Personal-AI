"""Abstract Base Class for Database Drivers."""
from abc import ABC, abstractmethod
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional


class IDatabaseDriver(ABC):
    """Unified database connection & execution driver port."""

    @property
    @abstractmethod
    def dialect(self) -> str:
        """Database engine identifier (e.g., 'sqlite', 'postgresql')."""
        pass

    @abstractmethod
    def connect(self) -> Any:
        """Establishes database connection."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Closes all database connections opened by this driver."""
        pass

    @contextmanager
    def transaction(self, immediate: bool = False) -> Iterator[None]:
        """Executes multiple statements inside an atomic database transaction."""
        yield

    @abstractmethod
    def execute(self, query: str, parameters: tuple = ()) -> int:
        """Executes a write query (INSERT, UPDATE, DELETE) and returns affected row count."""
        pass

    @abstractmethod
    def fetch_all(self, query: str, parameters: tuple = ()) -> List[Dict[str, Any]]:
        """Executes a read query and returns list of dict rows."""
        pass

    @abstractmethod
    def fetch_one(self, query: str, parameters: tuple = ()) -> Optional[Dict[str, Any]]:
        """Executes a read query and returns a single dict row or None."""
        pass
