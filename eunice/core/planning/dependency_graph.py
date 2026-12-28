"""Builds and validates Directed Acyclic Graphs (DAG) for step execution."""
from collections import deque
from typing import Dict, List
from eunice.core.schemas.contracts import StepStatus, TaskStep


class DependencyGraphBuilder:
    """Validates step prerequisites and finds runnable steps."""

    @staticmethod
    def validate_graph(steps: List[TaskStep]) -> List[str]:
        """Returns validation error messages for missing dependencies or cycles."""
        errors: List[str] = []
        valid_ids = {s.step_id for s in steps}
        in_degree: Dict[str, int] = {s.step_id: 0 for s in steps}
        dependents: Dict[str, List[str]] = {s.step_id: [] for s in steps}

        for step in steps:
            for dep in step.dependencies:
                if dep not in valid_ids:
                    errors.append(f"Step {step.order} references unknown dependency '{dep}'.")
                    continue
                if dep == step.step_id:
                    errors.append(f"Step {step.order} cannot depend on itself.")
                    continue
                in_degree[step.step_id] += 1
                dependents[dep].append(step.step_id)

        queue = deque(sid for sid, deg in in_degree.items() if deg == 0)
        visited = 0
        while queue:
            cur = queue.popleft()
            visited += 1
            for nxt in dependents[cur]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)

        if visited < len(steps):
            errors.append("Dependency cycle detected in task steps.")
        return errors

    @staticmethod
    def get_runnable_steps(steps: List[TaskStep]) -> List[TaskStep]:
        completed_ids = {s.step_id for s in steps if s.status == StepStatus.COMPLETED}
        runnable: List[TaskStep] = []

        for step in steps:
            if step.status == StepStatus.PENDING and all(dep in completed_ids for dep in step.dependencies):
                runnable.append(step)

        return runnable
