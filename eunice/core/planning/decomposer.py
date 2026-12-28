"""Decomposes high-level user goals into structured atomic task steps."""
import math
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from eunice.core.schemas.contracts import (
    ContinuousGoalSpec,
    ExecutionMode,
    RiskLevel,
    StepAction,
    Task,
    TaskStatus,
    TaskStep,
)
from .dependency_graph import DependencyGraphBuilder

_ORDER_TOKEN_RE = re.compile(r"^(?:step[-_]?)?(\d+)$", re.IGNORECASE)
_PAREN_SUFFIX_RE = re.compile(r"\(.*\)$")


def _normalize_tool_and_action(raw_tool: Any, raw_action: Any) -> Tuple[str, str]:
    """Normalizes dotted/colon tool specs (e.g. 'gmail.search') into separate (tool_name, action)."""
    tool_str = _PAREN_SUFFIX_RE.sub("", str(raw_tool or "os").strip().lower()).strip()
    action_str = _PAREN_SUFFIX_RE.sub("", str(raw_action or "").strip().lower()).strip()

    for sep in (".", ":"):
        if sep in tool_str:
            parts = [p.strip() for p in tool_str.split(sep, 1)]
            if parts[0]:
                tool_str = parts[0]
                inferred_action = parts[1] if len(parts) > 1 else ""
                if inferred_action and action_str in ("", "execute", f"{parts[0]}{sep}{inferred_action}"):
                    action_str = inferred_action
                break

    for sep in (".", ":"):
        if sep in action_str and action_str.startswith(f"{tool_str}{sep}"):
            action_str = action_str.split(sep, 1)[1].strip()

    return tool_str or "os", action_str or "execute"


def _normalize_dependencies(
    raw_deps: Any,
    order_to_step_id: Dict[int, str],
    valid_step_ids: set[str],
    own_step_id: str,
) -> List[str]:
    """Maps 1-based step numbers (e.g. 1, '1', 'step-1') or UUIDs to valid step_ids."""
    if not isinstance(raw_deps, list):
        return []

    resolved: List[str] = []
    for dep in raw_deps:
        target_id: str | None = None
        if isinstance(dep, int) and not isinstance(dep, bool):
            target_id = order_to_step_id.get(dep)
        elif isinstance(dep, str):
            trimmed = dep.strip()
            if trimmed in valid_step_ids:
                target_id = trimmed
            else:
                match = _ORDER_TOKEN_RE.match(trimmed)
                if match:
                    target_id = order_to_step_id.get(int(match.group(1)))

        if target_id and target_id != own_step_id and target_id not in resolved:
            resolved.append(target_id)
    return resolved


def _clamp_float(raw: Any, default: float, min_val: float, max_val: float) -> float:
    if isinstance(raw, bool) or raw is None:
        val = default
    else:
        try:
            val = float(raw)
        except (TypeError, ValueError):
            val = default
    if not math.isfinite(val):
        val = default
    return max(min_val, min(max_val, val))


def _clamp_int(raw: Any, default: int, min_val: int, max_val: int) -> int:
    if isinstance(raw, bool) or raw is None:
        val = default
    else:
        try:
            parsed = float(raw)
            val = int(parsed) if math.isfinite(parsed) else default
        except (TypeError, ValueError):
            val = default
    return max(min_val, min(max_val, val))


class GoalDecomposer:
    """Parses LLM task plans into normalized, executable Task graphs."""

    @staticmethod
    def extract_clarification(plan_data: Any) -> Optional[str]:
        """Returns a clarification question when planner reports missing required details."""
        if not isinstance(plan_data, dict):
            return None
        steps = plan_data.get("steps")
        initial_steps = plan_data.get("initial_steps")
        if (isinstance(steps, list) and len(steps) > 0) or (
            isinstance(initial_steps, list) and len(initial_steps) > 0
        ):
            return None
        if plan_data.get("needs_clarification"):
            msg = str(plan_data.get("message") or "").strip()
            return msg or (
                "Could you share the missing details (such as recipient, subject, or exact target) "
                "so I can complete that for you?"
            )
        return None

    @staticmethod
    def parse_plan_dict(plan_data: Dict[str, Any], conversation_id: str, user_goal: str, model_name: str) -> Task:
        task_id = str(uuid.uuid4())
        steps: List[TaskStep] = []
        raw_deps_by_index: List[Any] = []

        raw_steps = plan_data.get("steps", []) if isinstance(plan_data, dict) else []
        for i, s in enumerate(raw_steps):
            if not isinstance(s, dict):
                continue
            action_data = s.get("action", {}) if isinstance(s.get("action"), dict) else {}
            params = action_data.get("parameters", {})
            tool_name, action_name = _normalize_tool_and_action(
                action_data.get("tool_name"),
                action_data.get("action"),
            )
            action = StepAction(
                tool_name=tool_name,
                action=action_name,
                parameters=params if isinstance(params, dict) else {},
            )

            risk_str = str(s.get("risk_level", "SAFE")).upper()
            risk_level = RiskLevel[risk_str] if risk_str in RiskLevel.__members__ else RiskLevel.SAFE

            step = TaskStep(
                task_id=task_id,
                order=len(steps) + 1,
                description=str(s.get("description") or f"Step {len(steps) + 1}"),
                action=action,
                risk_level=risk_level,
                dependencies=[],
            )
            steps.append(step)
            raw_deps_by_index.append(s.get("dependencies", []))

        order_to_step_id = {step.order: step.step_id for step in steps}
        valid_ids = {step.step_id for step in steps}
        for step, raw_deps in zip(steps, raw_deps_by_index):
            step.dependencies = _normalize_dependencies(
                raw_deps=raw_deps,
                order_to_step_id=order_to_step_id,
                valid_step_ids=valid_ids,
                own_step_id=step.step_id,
            )

        graph_errors = DependencyGraphBuilder.validate_graph(steps)
        if graph_errors:
            # Strip cyclic backward edges cleanly (only allow dependencies on earlier steps)
            earlier_ids = set()
            for step in steps:
                step.dependencies = [d for d in step.dependencies if d in earlier_ids]
                earlier_ids.add(step.step_id)

        return Task(
            task_id=task_id,
            conversation_id=conversation_id,
            user_goal=user_goal,
            model_name=model_name,
            steps=steps,
            status=TaskStatus.READY,
        )

    @staticmethod
    def parse_continuous_spec(
        plan_data: Dict[str, Any],
        conversation_id: str,
        user_goal: str,
        model_name: str,
        max_duration: int = 300,
        default_poll: int = 4,
        max_iterations: int = 20,
    ) -> Tuple[Task, ContinuousGoalSpec]:
        data = plan_data if isinstance(plan_data, dict) else {}
        raw_initial = data.get("initial_steps")
        if not isinstance(raw_initial, list) or len(raw_initial) == 0:
            fallback_steps = data.get("steps")
            raw_initial = fallback_steps if isinstance(fallback_steps, list) else []

        task = GoalDecomposer.parse_plan_dict(
            plan_data={"steps": raw_initial},
            conversation_id=conversation_id,
            user_goal=user_goal,
            model_name=model_name,
        )

        upper_duration = max(5.0, float(max_duration))
        duration_seconds = _clamp_float(
            data.get("duration_seconds"),
            default=min(60.0, upper_duration),
            min_val=5.0,
            max_val=upper_duration,
        )

        default_poll_val = float(max(3, min(30, int(default_poll))))
        poll_interval_seconds = _clamp_float(
            data.get("poll_interval_seconds"),
            default=default_poll_val,
            min_val=3.0,
            max_val=30.0,
        )

        upper_iters = max(1, min(30, int(max_iterations)))
        max_iters = _clamp_int(
            data.get("max_iterations"),
            default=min(20, upper_iters),
            min_val=1,
            max_val=upper_iters,
        )

        raw_watch_tool = str(data.get("watch_tool") or "desktop").strip().lower()
        watch_tool = "web" if raw_watch_tool in ("web", "browser") else "desktop"
        watch_target = str(data.get("watch_target") or "").strip()
        loop_objective = str(data.get("loop_objective") or user_goal).strip() or user_goal

        spec = ContinuousGoalSpec(
            mode=ExecutionMode.CONTINUOUS,
            initial_steps=list(task.steps),
            loop_objective=loop_objective,
            watch_tool=watch_tool,
            watch_target=watch_target,
            duration_seconds=duration_seconds,
            poll_interval_seconds=poll_interval_seconds,
            max_iterations=max_iters,
        )
        return task, spec
