"""Generic Internal Execution Driver (DI-driven, zero hardcoded tools)."""
import time
from typing import List, Optional

from eunice.core.schemas.contracts import ExecutionResult, RiskLevel, StepAction
from eunice.execution.core.registry import ConnectorRegistry


class ExecutionDriver:
    """
    Generic dispatcher between Core/Driver and registered Execution connectors.
    Does NOT hardcode any specific app (gmail, filesystem, system, web, etc.).
    """

    def __init__(self, registry: ConnectorRegistry):
        self._registry = registry

    def get_registered_tools(self) -> List[str]:
        """Returns names of all currently registered tool connectors."""
        return [item["name"] for item in self._registry.list_all()]

    def get_connector(self, tool_name: str):
        """Returns the registered connector for tool_name (or None)."""
        return self._registry.get(tool_name)

    def get_action_risk(self, step_action: StepAction) -> Optional[RiskLevel]:
        """Looks up the declared RiskLevel for a tool action from its capability contract."""
        connector = self._registry.get(step_action.tool_name)
        if not connector:
            return None

        action_name = step_action.action.lower()
        for cap in connector.get_capabilities():
            if str(cap.get("action", "")).lower() == action_name:
                risk = cap.get("risk_level")
                if isinstance(risk, RiskLevel):
                    return risk
                if isinstance(risk, str) and risk.upper() in RiskLevel.__members__:
                    return RiskLevel[risk.upper()]
        return None

    async def execute_action(self, step_action: StepAction) -> ExecutionResult:
        """
        Validates tool & action existence, then delegates to the connector
        (which validates Pydantic parameter contracts before executing).
        """
        start = time.perf_counter()
        connector = self._registry.get(step_action.tool_name)
        if not connector:
            available = ", ".join(self.get_registered_tools()) or "None"
            return ExecutionResult(
                success=False,
                error=(
                    f"Unknown tool '{step_action.tool_name}'. "
                    f"Available registered tools: [{available}]. Please retry with a valid tool."
                ),
            )

        capabilities = connector.get_capabilities()
        valid_actions = [str(c.get("action", "")).lower() for c in capabilities]
        if step_action.action.lower() not in valid_actions:
            return ExecutionResult(
                success=False,
                error=(
                    f"Unknown action '{step_action.action}' for tool '{connector.name}'. "
                    f"Supported actions: [{', '.join(valid_actions)}]. Please retry with proper format."
                ),
            )

        result = await connector.execute(step_action.action, step_action.parameters)
        result.duration_seconds = round(time.perf_counter() - start, 4)
        return result
