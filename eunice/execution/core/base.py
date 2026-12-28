"""Abstract Base Class & Declarative Connector Engine for all EUNICE App Connectors."""
from abc import ABC, abstractmethod
import asyncio
from dataclasses import dataclass
import inspect
from typing import Any, Callable, Dict, List, Optional, Type
from pydantic import BaseModel, ValidationError

from eunice.core.schemas.contracts import ExecutionResult, RiskLevel


class BaseAppConnector(ABC):
    """Every app connector (Gmail, OS, Desktop, Web, MCP) implements this interface."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool name used in task actions (e.g., 'gmail')."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Brief summary of what this connector does."""
        pass

    @abstractmethod
    def get_capabilities(self) -> List[Dict[str, Any]]:
        """Returns the list of actions, parameters, and default risk levels this connector supports."""
        pass

    @abstractmethod
    async def execute(self, action: str, parameters: Dict[str, Any]) -> ExecutionResult:
        """Executes a requested action with parameters and returns an ExecutionResult."""
        pass

    async def close(self) -> None:
        """Optional async lifecycle cleanup hook called during registry shutdown."""
        return None


@dataclass(frozen=True)
class ActionSpec:
    """Declarative action definition used by DeclarativeConnector."""
    schema: Type[BaseModel]
    handler: Callable[[Any], Any]
    risk_level: RiskLevel
    description: str
    is_async: Optional[bool] = None


class DeclarativeConnector(BaseAppConnector, ABC):
    """
    Shared base eliminating duplicated capability-schema generation,
    Pydantic parameter validation, and sync/async dispatch across connectors.
    """

    def __init__(self, actions: Dict[str, ActionSpec]):
        self._actions: Dict[str, ActionSpec] = {k.lower(): v for k, v in actions.items()}

    def pre_execute_check(self) -> Optional[str]:
        """Optional readiness check (e.g., OAuth configured). Return error message or None."""
        return None

    def format_error(self, exc: Exception) -> str:
        """Optional exception formatter hook for connector-specific errors."""
        return str(exc)

    def get_capabilities(self) -> List[Dict[str, Any]]:
        return [
            {
                "action": action_name,
                "description": spec.description,
                "parameters": spec.schema.model_json_schema().get("properties", {}),
                "required": spec.schema.model_json_schema().get("required", []),
                "risk_level": spec.risk_level,
            }
            for action_name, spec in self._actions.items()
        ]

    async def execute(self, action: str, parameters: Dict[str, Any]) -> ExecutionResult:
        spec = self._actions.get((action or "").lower())
        if not spec:
            supported = ", ".join(self._actions.keys())
            return ExecutionResult(
                success=False,
                error=f"Unknown {self.name} action '{action}'. Supported actions: {supported}",
            )

        try:
            validated_params = spec.schema(**(parameters or {}))
        except ValidationError as exc:
            return ExecutionResult(
                success=False,
                error=f"Invalid parameters for '{action}': {exc.errors()}",
            )

        readiness_err = self.pre_execute_check()
        if readiness_err:
            return ExecutionResult(success=False, error=readiness_err)

        try:
            run_async = spec.is_async if spec.is_async is not None else inspect.iscoroutinefunction(spec.handler)
            if run_async:
                result = await spec.handler(validated_params)
            else:
                result = await asyncio.to_thread(spec.handler, validated_params)

            if isinstance(result, ExecutionResult):
                return result
            return ExecutionResult(success=True, output=result)
        except Exception as exc:
            return ExecutionResult(success=False, error=self.format_error(exc))
