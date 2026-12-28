"""Task Graph & Step Repository via IDatabaseDriver."""
import asyncio
import json
import time
from typing import Any, Dict, List, Optional

from eunice.core.schemas.contracts import (
    RiskLevel,
    StepAction,
    StepStatus,
    Task,
    TaskStatus,
    TaskStep,
)
from eunice.storage.contracts.base_driver import IDatabaseDriver
from eunice.storage.contracts.task_repo import ITaskRepository
from .common import parse_enum, safe_json_loads


class SQLiteTaskRepository(ITaskRepository):
    """Manages task graphs and steps atomically via IDatabaseDriver."""

    def __init__(self, driver: IDatabaseDriver):
        self.driver = driver

    @staticmethod
    def _serialize_output(output: Any) -> Optional[str]:
        if output is None:
            return None
        if isinstance(output, str):
            return output
        return json.dumps(output, ensure_ascii=False)

    @staticmethod
    def _deserialize_output(raw: Optional[str]) -> Any:
        if raw is None:
            return None
        trimmed = raw.lstrip()
        if trimmed.startswith(("{", "[")):
            try:
                return json.loads(raw)
            except (json.JSONDecodeError, TypeError):
                return raw
        return raw

    @classmethod
    def _step_params(cls, step: TaskStep) -> tuple:
        return (
            step.step_id,
            step.task_id,
            step.order,
            step.description,
            step.action.tool_name,
            step.action.action,
            json.dumps(step.action.parameters),
            step.risk_level.value,
            step.status.value,
            json.dumps(step.dependencies),
            cls._serialize_output(step.output),
            step.error,
            step.started_at,
            step.completed_at,
        )

    _STEP_UPSERT_SQL = """
    INSERT INTO task_steps
    (step_id, task_id, order_num, description, tool_name, action_name, parameters_json,
     risk_level, status, dependencies_json, output_text, error_text, started_at, completed_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT (step_id) DO UPDATE SET
        order_num = EXCLUDED.order_num,
        description = EXCLUDED.description,
        tool_name = EXCLUDED.tool_name,
        action_name = EXCLUDED.action_name,
        parameters_json = EXCLUDED.parameters_json,
        risk_level = EXCLUDED.risk_level,
        status = EXCLUDED.status,
        dependencies_json = EXCLUDED.dependencies_json,
        output_text = EXCLUDED.output_text,
        error_text = EXCLUDED.error_text,
        started_at = EXCLUDED.started_at,
        completed_at = EXCLUDED.completed_at
    """

    def _save_task_sync(self, task: Task) -> None:
        query_task = """
        INSERT INTO tasks (task_id, conversation_id, user_goal, model_name, status, result_summary, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (task_id) DO UPDATE SET
            conversation_id = EXCLUDED.conversation_id,
            user_goal = EXCLUDED.user_goal,
            model_name = EXCLUDED.model_name,
            status = EXCLUDED.status,
            result_summary = EXCLUDED.result_summary,
            updated_at = EXCLUDED.updated_at
        """
        with self.driver.transaction(immediate=True):
            self.driver.execute(
                query_task,
                (
                    task.task_id,
                    task.conversation_id,
                    task.user_goal,
                    task.model_name,
                    task.status.value,
                    task.result_summary,
                    task.created_at,
                    task.updated_at,
                ),
            )
            for step in task.steps:
                self.driver.execute(self._STEP_UPSERT_SQL, self._step_params(step))

    async def save_task(self, task: Task) -> None:
        await asyncio.to_thread(self._save_task_sync, task)

    @classmethod
    def _row_to_step(cls, sr: Dict[str, Any]) -> TaskStep:
        action = StepAction(
            tool_name=sr["tool_name"],
            action=sr["action_name"],
            parameters=safe_json_loads(sr.get("parameters_json"), {}),
        )
        return TaskStep(
            step_id=sr["step_id"],
            task_id=sr["task_id"],
            order=sr["order_num"],
            description=sr["description"],
            action=action,
            risk_level=parse_enum(RiskLevel, sr.get("risk_level"), RiskLevel.SAFE),
            status=parse_enum(StepStatus, sr.get("status"), StepStatus.PENDING),
            dependencies=safe_json_loads(sr.get("dependencies_json"), []),
            output=cls._deserialize_output(sr.get("output_text")),
            error=sr.get("error_text"),
            started_at=sr.get("started_at"),
            completed_at=sr.get("completed_at"),
        )

    @classmethod
    def _row_to_task(cls, row: Dict[str, Any], steps_rows: List[Dict[str, Any]]) -> Task:
        return Task(
            task_id=row["task_id"],
            conversation_id=row["conversation_id"],
            user_goal=row["user_goal"],
            model_name=row["model_name"],
            status=parse_enum(TaskStatus, row.get("status"), TaskStatus.PLANNING),
            result_summary=row.get("result_summary"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            steps=[cls._row_to_step(sr) for sr in steps_rows],
        )

    def _get_task_sync(self, task_id: str) -> Optional[Task]:
        row = self.driver.fetch_one("SELECT * FROM tasks WHERE task_id = ?", (task_id,))
        if not row:
            return None
        steps_rows = self.driver.fetch_all(
            "SELECT * FROM task_steps WHERE task_id = ? ORDER BY order_num ASC",
            (task_id,),
        )
        return self._row_to_task(row, steps_rows)

    async def get_task(self, task_id: str) -> Optional[Task]:
        return await asyncio.to_thread(self._get_task_sync, task_id)

    async def update_task_status(self, task_id: str, status: TaskStatus) -> None:
        await asyncio.to_thread(
            self.driver.execute,
            "UPDATE tasks SET status = ?, updated_at = ? WHERE task_id = ?",
            (status.value, time.time(), task_id),
        )

    async def update_step(self, step: TaskStep) -> None:
        await asyncio.to_thread(self.driver.execute, self._STEP_UPSERT_SQL, self._step_params(step))

    def _list_recent_tasks_sync(self, limit: int) -> List[Task]:
        task_rows = self.driver.fetch_all(
            "SELECT * FROM tasks ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        )
        if not task_rows:
            return []

        task_ids = [r["task_id"] for r in task_rows]
        placeholders = ", ".join("?" for _ in task_ids)
        all_step_rows = self.driver.fetch_all(
            f"SELECT * FROM task_steps WHERE task_id IN ({placeholders}) ORDER BY order_num ASC",
            tuple(task_ids),
        )
        steps_by_task: Dict[str, List[Dict[str, Any]]] = {tid: [] for tid in task_ids}
        for sr in all_step_rows:
            bucket = steps_by_task.get(sr["task_id"])
            if bucket is not None:
                bucket.append(sr)

        return [self._row_to_task(row, steps_by_task.get(row["task_id"], [])) for row in task_rows]

    async def list_recent_tasks(self, limit: int = 20) -> List[Task]:
        return await asyncio.to_thread(self._list_recent_tasks_sync, limit)

    def _recover_stale_tasks_sync(self, error_text: str) -> int:
        now = time.time()
        with self.driver.transaction(immediate=True):
            self.driver.execute(
                """
                UPDATE task_steps
                SET status = ?, error_text = COALESCE(error_text, ?), completed_at = COALESCE(completed_at, ?)
                WHERE status IN (?, ?)
                """,
                (
                    StepStatus.FAILED.value,
                    error_text,
                    now,
                    StepStatus.RUNNING.value,
                    StepStatus.AWAITING_APPROVAL.value,
                ),
            )
            count = self.driver.execute(
                """
                UPDATE tasks
                SET status = ?, result_summary = COALESCE(result_summary, ?), updated_at = ?
                WHERE status IN (?, ?, ?)
                """,
                (
                    TaskStatus.FAILED.value,
                    error_text,
                    now,
                    TaskStatus.IN_PROGRESS.value,
                    TaskStatus.PLANNING.value,
                    TaskStatus.AWAITING_APPROVAL.value,
                ),
            )
        return int(count or 0)

    async def recover_stale_tasks(self, error_text: str = "Interrupted by process restart.") -> int:
        return await asyncio.to_thread(self._recover_stale_tasks_sync, error_text)
