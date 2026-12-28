"""Builds the standardized Contract Menu for the AI Planner from registered connectors."""
from typing import Any, Collection, Dict, List, Optional
from eunice.execution.core.registry import ConnectorRegistry


class ContractMenuBuilder:
    """Generates clean tool/action/parameter menus without exposing execution internals."""

    def __init__(self, registry: ConnectorRegistry):
        self._registry = registry

    def get_registered_tool_names(self) -> List[str]:
        """Returns canonical lowercase names of all currently registered tools."""
        return [str(entry["name"]).strip().lower() for entry in self._registry.list_all()]

    def get_menu_dict(self, tool_names: Optional[Collection[str]] = None) -> List[Dict[str, Any]]:
        """Returns structured capability contracts for registered tools (optionally pre-filtered)."""
        allowed = (
            {str(name).strip().lower() for name in tool_names if str(name).strip()}
            if tool_names is not None
            else None
        )
        entries = self._registry.list_all()
        if allowed:
            filtered = [e for e in entries if str(e["name"]).strip().lower() in allowed]
            if filtered:
                entries = filtered

        menu: List[Dict[str, Any]] = []
        for entry in entries:
            actions_summary = []
            for cap in entry.get("capabilities", []):
                risk = cap.get("risk_level")
                risk_str = risk.value if hasattr(risk, "value") else str(risk)
                actions_summary.append({
                    "action": cap.get("action"),
                    "description": cap.get("description", ""),
                    "parameters": cap.get("parameters", {}),
                    "required": cap.get("required", []),
                    "risk_level": risk_str,
                })
            menu.append({
                "tool_name": entry["name"],
                "description": entry["description"],
                "actions": actions_summary,
            })
        return menu

    def get_menu_prompt(self, tool_names: Optional[Collection[str]] = None) -> str:
        """Formats the contract menu as a concise, token-efficient prompt section for the LLM."""
        lines = ["AVAILABLE TOOLS & EXACT CONTRACTS (* = required, ? = optional):"]
        for tool in self.get_menu_dict(tool_names=tool_names):
            lines.append(f"\n[{tool['tool_name']}] - {tool['description']}")
            for act in tool["actions"]:
                req = set(act.get("required", []))
                params_desc = []
                for p_name, p_info in act.get("parameters", {}).items():
                    p_type = p_info.get("type", "any")
                    marker = "*" if p_name in req else "?"
                    params_desc.append(f"{p_name}{marker}: {p_type}")
                sig = ", ".join(params_desc) or "none"
                lines.append(
                    f'  - tool_name="{tool["tool_name"]}" | action="{act["action"]}" '
                    f'| params: {sig} | [{act["risk_level"]}] — {act["description"]}'
                )
        return "\n".join(lines)
