"""Bounded in-memory registry of active tasks and their step states."""
import time
from typing import Dict, Optional
from eunice.core.schemas.contracts import StepStatus, Task, TaskStatus

_TERMINAL_STATUSES = (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED)


class TaskGraphRegistry:
    """Stores and tracks active task graphs in runtime without unbounded growth."""

    def __init__(self, max_tasks: int = 100):
        self._tasks: Dict[str, Task] = {}
        self._max_tasks = max(10, max_tasks)

    def _evict_if_full(self) -> None:
        while len(self._tasks) >= self._max_tasks:
            terminal_id = next(
                (tid for tid, t in self._tasks.items() if t.status in _TERMINAL_STATUSES),
                None,
            )
            victim = terminal_id or next(iter(self._tasks))
            self._tasks.pop(victim, None)

    def register_task(self, task: Task) -> None:
        if task.task_id not in self._tasks:
            self._evict_if_full()
        self._tasks[task.task_id] = task

    def get_task(self, task_id: str) -> Optional[Task]:
        return self._tasks.get(task_id)

    def remove_task(self, task_id: str) -> None:
        self._tasks.pop(task_id, None)

    def update_task_status(self, task_id: str, status: TaskStatus) -> None:
        task = self.get_task(task_id)
        if not task:
            return
        task.status = status
        task.updated_at = time.time()

    def update_step_status(
        self,
        task_id: str,
        step_id: str,
        status: StepStatus,
        output=None,
        error=None,
    ) -> None:
        task = self.get_task(task_id)
        if not task:
            return
        now = time.time()
        for step in task.steps:
            if step.step_id == step_id:
                step.status = status
                if status == StepStatus.RUNNING and step.started_at is None:
                    step.started_at = now
                if status in (StepStatus.COMPLETED, StepStatus.FAILED, StepStatus.SKIPPED):
                    step.completed_at = now
                if output is not None:
                    step.output = output
                if error is not None:
                    step.error = error
                task.updated_at = now
                break
