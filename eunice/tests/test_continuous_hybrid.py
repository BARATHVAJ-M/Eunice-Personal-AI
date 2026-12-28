"""Black-box acceptance and regression tests for EUNICE Hybrid Continuous Engine."""
from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
import time
from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from eunice.core.context.token_budget import TokenBudgetManager
from eunice.core.orchestrator import CognitiveOrchestrator
from eunice.core.planning.decomposer import GoalDecomposer
from eunice.core.planning.goal_planner import GoalPlanner, PlanOutcome
from eunice.core.safety.policy_engine import PolicyEngine
from eunice.core.scheduler.service import SchedulerService
from eunice.core.schemas.contracts import (
    ConfirmationRequest,
    ConfirmationResponse,
    ContinuousGoalSpec,
    ExecutionMode,
    ExecutionResult,
    RiskLevel,
    StepAction,
    StepStatus,
    Task,
    TaskApprovalLease,
    TaskStatus,
    TaskStep,
)
from eunice.core.schemas.events import EventType
from eunice.core.tasks.continuous_runner import ContinuousTaskController
from eunice.core.tasks.runner import TaskRunner
from eunice.core.tasks.service import TaskManagerService
from eunice.core.tasks.synthesizer import TaskResponseSynthesizer
from eunice.driver import DriverContainer
from eunice.execution.core import ConnectorRegistry, load_default_connectors
from eunice.execution.modules.desktop import DesktopConnector, uia_driver
from eunice.foundation.api import routes_tasks
from eunice.foundation.bootstrap.runtime import app_runtime
from eunice.foundation.config import settings
from eunice.models.ollama_client import OllamaClient
from eunice.models.prompt_builder import PromptBuilder
from eunice.models.router import RouteIntent, TrafficCopRouter
from eunice.storage.contracts.audit_repo import IAuditRepository
from eunice.storage.contracts.task_repo import ITaskRepository

EUNICE_DIR = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Shared In-Memory Test Doubles
# ---------------------------------------------------------------------------


class _InMemoryTaskRepo(ITaskRepository):
    def __init__(self) -> None:
        self.tasks: Dict[str, Task] = {}

    async def save_task(self, task: Task) -> None:
        self.tasks[task.task_id] = task.model_copy(deep=True)

    async def get_task(self, task_id: str) -> Optional[Task]:
        t = self.tasks.get(task_id)
        return t.model_copy(deep=True) if t else None

    async def update_task_status(self, task_id: str, status: TaskStatus) -> None:
        if task_id in self.tasks:
            self.tasks[task_id].status = status

    async def update_step(self, step: TaskStep) -> None:
        t = self.tasks.get(step.task_id)
        if not t:
            return
        for idx, existing in enumerate(t.steps):
            if existing.step_id == step.step_id:
                t.steps[idx] = step.model_copy(deep=True)
                return
        t.steps.append(step.model_copy(deep=True))

    async def list_recent_tasks(self, limit: int = 20) -> List[Task]:
        return list(self.tasks.values())[:limit]


class _RecordingAuditRepo(IAuditRepository):
    def __init__(self) -> None:
        self.entries: List[Dict[str, Any]] = []

    async def log_audit(
        self,
        task_id: Optional[str],
        step_id: Optional[str],
        action_type: str,
        command_details: str,
        risk_level: str,
        user_approved: bool,
    ) -> None:
        self.entries.append(
            {
                "task_id": task_id,
                "step_id": step_id,
                "action_type": action_type,
                "command_details": command_details,
                "risk_level": risk_level,
                "user_approved": user_approved,
            }
        )


class _FakeDriver:
    def __init__(
        self,
        risk_map: Optional[Dict[tuple[str, str], RiskLevel]] = None,
        exec_handler=None,
        connectors: Optional[Dict[str, Any]] = None,
    ) -> None:
        self._risk_map = risk_map or {}
        self._exec_handler = exec_handler
        self._connectors = connectors or {}

    def get_connector(self, tool_name: str):
        return self._connectors.get(tool_name)

    def get_action_risk(self, step_action: StepAction) -> Optional[RiskLevel]:
        return self._risk_map.get((step_action.tool_name, step_action.action))

    async def execute_action(self, step_action: StepAction) -> ExecutionResult:
        if self._exec_handler is not None:
            res = self._exec_handler(step_action)
            if asyncio.iscoroutine(res):
                return await res
            return res
        return ExecutionResult(success=True, output={"ok": True})


class _SequenceLLM:
    def __init__(self, json_responses: List[Dict[str, Any]]) -> None:
        self._responses = list(json_responses)
        self.calls: List[List[Dict[str, str]]] = []

    async def generate_json(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        think_and_flush: Optional[bool] = None,
    ) -> Dict[str, Any]:
        self.calls.append(messages)
        if not self._responses:
            raise AssertionError("Unexpected extra generate_json call")
        return self._responses.pop(0)

    async def resolve_chat_model(self, requested_model: Optional[str] = None) -> str:
        return requested_model or settings.models.default_model


def _make_task(task_id: str = "task-1", conv_id: str = "conv-1", steps: Optional[List[TaskStep]] = None) -> Task:
    return Task(
        task_id=task_id,
        conversation_id=conv_id,
        user_goal="Test continuous goal",
        model_name="qwen3.5:4b",
        steps=steps or [],
        status=TaskStatus.READY,
    )


# ---------------------------------------------------------------------------
# 1. Hybrid DAG vs. Bounded ContinuousGoalSpec Routing & Planning
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "expected_intent"),
    [
        ("task: chat with person01", RouteIntent.TASK),
        ("task: Open WhatsApp and check unread messages", RouteIntent.TASK),
        ("task: keep checking my inbox for updates", RouteIntent.TASK),
        ("task: monitor the chat window for 1 minute", RouteIntent.TASK),
        ("task: message alice hello", RouteIntent.TASK),
        ("do this task: reply to bob on WhatsApp", RouteIntent.TASK),
        ("run a task to stay active for 45 seconds", RouteIntent.TASK),
        ("task check gmail for unread messages", RouteIntent.TASK),
        ("show cpu telemetry as a task", RouteIntent.TASK),
        ("show cpu telemetry", RouteIntent.CHAT),
        ("What is a task in an OS?", RouteIntent.CHAT),
        ("Hello, how are you today?", RouteIntent.CHAT),
        ("Explain how hash tables work in simple words", RouteIntent.CHAT),
        ("Tell me a short joke", RouteIntent.CHAT),
    ],
)
def test_traffic_cop_router_continuous_and_chat_intents(message: str, expected_intent: RouteIntent):
    decision = TrafficCopRouter.decide_route(message)
    assert decision.intent == expected_intent


@pytest.mark.asyncio
async def test_goal_planner_static_dag_vs_bounded_continuous_and_clamping():
    dag_llm = _SequenceLLM(
        [
            {
                "mode": "dag",
                "steps": [
                    {
                        "description": "Check laptop CPU and RAM telemetry",
                        "action": {"tool_name": "os", "action": "get_telemetry", "parameters": {}},
                        "risk_level": "SAFE",
                        "dependencies": [],
                    }
                ],
            }
        ]
    )
    planner = GoalPlanner(llm_client=dag_llm)  # type: ignore[arg-type]
    dag_outcome = await planner.plan_goal(
        goal="check cpu telemetry",
        conversation_id="conv-dag",
        model_name="qwen3.5:4b",
        include_history=False,
    )
    assert dag_outcome.task is not None
    assert len(dag_outcome.task.steps) == 1
    assert dag_outcome.continuous_spec is None

    cont_llm = _SequenceLLM(
        [
            {
                "mode": "continuous",
                "duration_seconds": 9999,
                "poll_interval_seconds": 0.2,
                "max_iterations": 500,
                "watch_tool": "desktop",
                "watch_target": "WhatsApp",
                "loop_objective": "Chat with person01",
                "initial_steps": [
                    {
                        "description": "Focus WhatsApp",
                        "action": {
                            "tool_name": "desktop",
                            "action": "launch_or_focus",
                            "parameters": {"app_or_title": "WhatsApp"},
                        },
                        "risk_level": "ELEVATED",
                        "dependencies": [],
                    }
                ],
            }
        ]
    )
    cont_planner = GoalPlanner(llm_client=cont_llm)  # type: ignore[arg-type]
    cont_outcome = await cont_planner.plan_goal(
        goal="Open WhatsApp and chat with person01 for 1 minute",
        conversation_id="conv-cont",
        model_name="qwen3.5:4b",
        include_history=False,
    )
    assert cont_outcome.task is not None
    assert cont_outcome.continuous_spec is not None
    spec = cont_outcome.continuous_spec
    assert spec.mode == ExecutionMode.CONTINUOUS
    assert spec.duration_seconds == float(settings.safety.max_continuous_seconds)
    assert spec.poll_interval_seconds == 3.0
    assert spec.max_iterations == min(30, int(settings.safety.max_continuous_iterations))
    assert spec.watch_tool == "desktop"
    assert spec.watch_target == "WhatsApp"
    assert len(spec.initial_steps) == 1

    # Direct decomposer edge-case clamping (non-finite/bool/negative values + browser alias)
    _, edge_spec = GoalDecomposer.parse_continuous_spec(
        plan_data={
            "duration_seconds": True,
            "poll_interval_seconds": float("nan"),
            "max_iterations": -10,
            "watch_tool": "browser",
            "watch_target": "https://example.com",
            "loop_objective": "Monitor page",
            "initial_steps": [],
        },
        conversation_id="conv-edge",
        user_goal="Monitor page",
        model_name="qwen3.5:4b",
        max_duration=120,
        default_poll=5,
        max_iterations=15,
    )
    assert edge_spec.duration_seconds == 60.0
    assert edge_spec.poll_interval_seconds == 5.0
    assert edge_spec.max_iterations == 1
    assert edge_spec.watch_tool == "web"


@pytest.mark.asyncio
async def test_goal_planner_allow_continuous_false_and_scheduler_safety():
    # When allow_continuous=False and initial_steps exist, force DAG mode
    llm_with_initial = _SequenceLLM(
        [
            {
                "mode": "continuous",
                "loop_objective": "Check CPU",
                "initial_steps": [
                    {
                        "description": "Get CPU telemetry",
                        "action": {"tool_name": "os", "action": "get_telemetry", "parameters": {}},
                        "risk_level": "SAFE",
                        "dependencies": [],
                    }
                ],
            }
        ]
    )
    planner = GoalPlanner(llm_client=llm_with_initial)  # type: ignore[arg-type]
    outcome = await planner.plan_goal(
        goal="Monitor CPU for 1 minute",
        conversation_id="schedule-preview",
        model_name="qwen3.5:4b",
        include_history=False,
        allow_continuous=False,
    )
    assert outcome.task is not None
    assert outcome.continuous_spec is None
    assert len(outcome.task.steps) == 1

    # Continuous-only JSON with no steps is rejected when allow_continuous=False
    llm_no_steps = _SequenceLLM(
        [
            {"mode": "continuous", "loop_objective": "Watch screen", "watch_target": "Notepad"},
            {"mode": "continuous", "loop_objective": "Watch screen", "watch_target": "Notepad"},
        ]
    )
    planner_no_steps = GoalPlanner(llm_client=llm_no_steps)  # type: ignore[arg-type]
    bad_outcome = await planner_no_steps.plan_goal(
        goal="Watch notepad",
        conversation_id="schedule-preview",
        model_name="qwen3.5:4b",
        include_history=False,
        allow_continuous=False,
    )
    assert bad_outcome.task is None
    assert bad_outcome.continuous_spec is None
    assert bad_outcome.error_message is not None

    # SchedulerService._plan_steps explicitly passes allow_continuous=False
    sched = SchedulerService(
        schedule_repo=AsyncMock(),
        execution_driver=_FakeDriver(),  # type: ignore[arg-type]
        llm_client=_SequenceLLM([]),  # type: ignore[arg-type]
    )
    mock_plan_goal = AsyncMock(
        return_value=PlanOutcome(
            task=_make_task(
                steps=[
                    TaskStep(
                        task_id="t1",
                        order=1,
                        description="Check telemetry",
                        action=StepAction(tool_name="os", action="get_telemetry", parameters={}),
                    )
                ]
            )
        )
    )
    sched._planner.plan_goal = mock_plan_goal  # type: ignore[method-assign]
    steps = await sched._plan_steps("Check telemetry", "qwen3.5:4b", "schedule-preview")
    assert len(steps) == 1
    assert mock_plan_goal.await_args.kwargs["allow_continuous"] is False


@pytest.mark.asyncio
async def test_task_runner_branches_dag_vs_continuous():
    repo = _InMemoryTaskRepo()
    orch = CognitiveOrchestrator(
        execution_driver=_FakeDriver(),
        policy_engine=PolicyEngine(strict_mode=True),
        task_repo=repo,
    )
    synth = TaskResponseSynthesizer(llm_client=None)

    dag_task = _make_task(
        task_id="dag-1",
        steps=[
            TaskStep(
                task_id="dag-1",
                order=1,
                description="Telemetry",
                action=StepAction(tool_name="os", action="get_telemetry", parameters={}),
            )
        ],
    )
    dag_planner = SimpleNamespace(
        plan_goal=AsyncMock(return_value=PlanOutcome(task=dag_task, continuous_spec=None))
    )
    cont_controller = SimpleNamespace(run=AsyncMock())
    runner = TaskRunner(
        orchestrator=orch,
        task_repo=repo,
        llm_client=_SequenceLLM([]),  # type: ignore[arg-type]
        synthesizer=synth,
        planner=dag_planner,  # type: ignore[arg-type]
        continuous_controller=cont_controller,  # type: ignore[arg-type]
    )
    dag_events = [ev async for ev in runner.run_goal("check cpu", "conv-1", "qwen3.5:4b")]
    assert any(e.event_type == EventType.TASK_CREATED.value for e in dag_events)
    assert any(e.event_type == EventType.STEP_COMPLETED.value for e in dag_events)
    assert cont_controller.run.call_count == 0

    cont_task = _make_task(task_id="cont-1")
    cont_spec = ContinuousGoalSpec(loop_objective="Chat", watch_tool="desktop", watch_target="WhatsApp")
    cont_planner = SimpleNamespace(
        plan_goal=AsyncMock(return_value=PlanOutcome(task=cont_task, continuous_spec=cont_spec))
    )

    async def _fake_cont_run(**kwargs):
        from eunice.core.tasks.schemas import TaskStreamEvent

        yield TaskStreamEvent(
            event_type=EventType.TASK_STATUS_CHANGED.value,
            task_id=cont_task.task_id,
            payload={"status": TaskStatus.COMPLETED.value},
        )

    cont_runner = TaskRunner(
        orchestrator=orch,
        task_repo=repo,
        llm_client=_SequenceLLM([]),  # type: ignore[arg-type]
        synthesizer=synth,
        planner=cont_planner,  # type: ignore[arg-type]
        continuous_controller=SimpleNamespace(run=_fake_cont_run),  # type: ignore[arg-type]
    )
    cont_events = [ev async for ev in cont_runner.run_goal("chat with person01", "conv-2", "qwen3.5:4b")]
    assert [e.event_type for e in cont_events] == [
        EventType.TASK_CREATED.value,
        EventType.TASK_STATUS_CHANGED.value,
    ]


# ---------------------------------------------------------------------------
# 2. Zero-LLM Observation Diffing & Compact Loop Prompt
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_continuous_controller_zero_llm_diffing_5_ticks():
    repo = _InMemoryTaskRepo()
    inspect_calls: List[Dict[str, Any]] = []
    # 5 poll ticks: tick 1 initial, ticks 2-3 unchanged (tick 3 has whitespace variance),
    # tick 4 changed -> "act", tick 5 updated -> "done"
    observations = [
        {"window_title": "WhatsApp", "elements": [{"index": 0, "type": "Text", "name": "person01: Hi"}]},
        {"window_title": "WhatsApp", "elements": [{"index": 0, "type": "Text", "name": "person01: Hi"}]},
        {"window_title": "WhatsApp", "elements": [{"index": 0, "type": "Text", "name": "person01:   Hi "}]},
        {
            "window_title": "WhatsApp",
            "elements": [{"index": 0, "type": "Text", "name": "person01: Are you free?"}],
        },
        {"window_title": "WhatsApp", "elements": [{"index": 0, "type": "Text", "name": "You: Yes!"}]},
    ]

    def _exec_handler(step_action: StepAction) -> ExecutionResult:
        if step_action.action == "inspect_window":
            inspect_calls.append(dict(step_action.parameters))
            idx = min(len(inspect_calls) - 1, len(observations) - 1)
            return ExecutionResult(success=True, output=observations[idx])
        if step_action.action == "type_text":
            return ExecutionResult(success=True, output={"typed": True})
        return ExecutionResult(success=True, output={})

    driver = _FakeDriver(
        risk_map={
            ("desktop", "inspect_window"): RiskLevel.SAFE,
            ("desktop", "type_text"): RiskLevel.ELEVATED,
        },
        exec_handler=_exec_handler,
    )
    orch = CognitiveOrchestrator(
        execution_driver=driver,
        policy_engine=PolicyEngine(strict_mode=False),
        task_repo=repo,
    )

    decisions = [
        {"status": "wait", "reason": "Waiting for incoming question"},
        {
            "status": "act",
            "description": "Reply yes",
            "action": {
                "tool_name": "desktop",
                "action": "type_text",
                "parameters": {"text": "Yes!", "press_enter": True},
            },
        },
        {"status": "done", "summary": "Replied to person01 cleanly."},
    ]
    decide_mock = AsyncMock(side_effect=decisions)
    planner = SimpleNamespace(decide_next_step=decide_mock)

    controller = ContinuousTaskController(
        orchestrator=orch,
        task_repo=repo,
        planner=planner,  # type: ignore[arg-type]
        synthesizer=TaskResponseSynthesizer(llm_client=None),
    )

    task = _make_task(task_id="task-diff")
    await repo.save_task(task)
    spec = ContinuousGoalSpec(
        loop_objective="Chat with person01",
        watch_tool="desktop",
        watch_target="WhatsApp",
        duration_seconds=5.0,
        poll_interval_seconds=0.01,
        max_iterations=10,
    )

    events = [ev async for ev in controller.run(task, spec, "qwen3.5:4b", "conv-diff")]

    assert len(inspect_calls) == 5
    assert all(call.get("prioritize_tail") is True for call in inspect_calls)
    # Only ticks 1, 4, and 5 called the LLM; ticks 2 & 3 were skipped by zero-LLM diffing
    assert decide_mock.await_count == 3
    assert task.status == TaskStatus.COMPLETED
    assert "Replied to person01 cleanly." in (task.result_summary or "")
    assert any(e.event_type == EventType.STEP_COMPLETED.value for e in events)


@pytest.mark.asyncio
async def test_continuous_controller_failed_act_resets_obs_hash_for_recovery():
    repo = _InMemoryTaskRepo()
    screen_state = {"window_title": "WhatsApp", "elements": [{"index": 0, "type": "Text", "name": "Static"}]}
    type_attempts = 0

    def _exec_handler(step_action: StepAction) -> ExecutionResult:
        nonlocal type_attempts
        if step_action.action == "inspect_window":
            return ExecutionResult(success=True, output=dict(screen_state))
        if step_action.action == "type_text":
            type_attempts += 1
            if type_attempts == 1:
                return ExecutionResult(success=False, error="Target control not found")
            screen_state["elements"] = [{"index": 0, "type": "Text", "name": "Sent: hi"}]
            return ExecutionResult(success=True, output={"typed": True})
        return ExecutionResult(success=True, output={})

    driver = _FakeDriver(
        risk_map={
            ("desktop", "inspect_window"): RiskLevel.SAFE,
            ("desktop", "type_text"): RiskLevel.ELEVATED,
        },
        exec_handler=_exec_handler,
    )
    orch = CognitiveOrchestrator(
        execution_driver=driver,
        policy_engine=PolicyEngine(strict_mode=False),
        task_repo=repo,
    )

    decisions = [
        {
            "status": "act",
            "description": "Type with bad target",
            "action": {
                "tool_name": "desktop",
                "action": "type_text",
                "parameters": {"text": "hi", "target_element": "MissingBox"},
            },
        },
        {
            "status": "act",
            "description": "Retry typing without target_element",
            "action": {
                "tool_name": "desktop",
                "action": "type_text",
                "parameters": {"text": "hi"},
            },
        },
        {"status": "done", "summary": "Recovered after failed step."},
    ]
    decide_mock = AsyncMock(side_effect=decisions)
    controller = ContinuousTaskController(
        orchestrator=orch,
        task_repo=repo,
        planner=SimpleNamespace(decide_next_step=decide_mock),  # type: ignore[arg-type]
        synthesizer=TaskResponseSynthesizer(llm_client=None),
    )

    task = _make_task(task_id="task-recover")
    await repo.save_task(task)
    spec = ContinuousGoalSpec(
        loop_objective="Send hi",
        watch_tool="desktop",
        watch_target="WhatsApp",
        duration_seconds=5.0,
        poll_interval_seconds=0.01,
        max_iterations=5,
    )
    _ = [ev async for ev in controller.run(task, spec, "qwen3.5:4b", "conv-rec")]

    assert type_attempts == 2
    assert decide_mock.await_count == 3
    # Second call happened despite identical observation and saw the failed step error
    second_call_steps = decide_mock.await_args_list[1].kwargs["recent_steps"]
    assert any("Target control not found" in (s.get("error") or "") for s in second_call_steps)
    assert task.status == TaskStatus.COMPLETED


@pytest.mark.asyncio
@pytest.mark.parametrize("missing_connector", [False, True])
async def test_continuous_controller_web_missing_browser_page_graceful(missing_connector: bool):
    repo = _InMemoryTaskRepo()

    if missing_connector:
        connectors = {}
    else:
        fake_session = SimpleNamespace(
            extract_compact_dom=AsyncMock(side_effect=RuntimeError("No active browser page."))
        )
        connectors = {"web": SimpleNamespace(browser_session=fake_session)}

    driver = _FakeDriver(connectors=connectors)
    orch = CognitiveOrchestrator(
        execution_driver=driver,
        policy_engine=PolicyEngine(strict_mode=True),
        task_repo=repo,
    )
    decide_mock = AsyncMock(return_value={"status": "done", "summary": "No browser page open."})
    controller = ContinuousTaskController(
        orchestrator=orch,
        task_repo=repo,
        planner=SimpleNamespace(decide_next_step=decide_mock),  # type: ignore[arg-type]
        synthesizer=TaskResponseSynthesizer(llm_client=None),
    )

    task = _make_task(task_id=f"task-web-{missing_connector}")
    await repo.save_task(task)
    spec = ContinuousGoalSpec(
        loop_objective="Watch web chat",
        watch_tool="web",
        watch_target="https://web.example.com",
        duration_seconds=5.0,
        poll_interval_seconds=0.01,
        max_iterations=3,
    )
    _ = [ev async for ev in controller.run(task, spec, "qwen3.5:4b", "conv-web")]

    assert decide_mock.await_count == 1
    obs = decide_mock.await_args.kwargs["observation"]
    assert obs["status"] == "no_active_page"
    assert task.status == TaskStatus.COMPLETED


@pytest.mark.parametrize("watch_tool", ["desktop", "web"])
def test_prompt_builder_next_step_messages_filtered_and_compact(watch_tool: str):
    reg = ConnectorRegistry()
    load_default_connectors(reg, settings)
    custom_container = DriverContainer(reg)

    large_obs = {
        "window_title": "App",
        "elements": [{"index": i, "type": "Text", "name": f"Message line {i} " * 4} for i in range(60)],
    }
    recent_steps = [
        {
            "order": i,
            "description": f"Step {i}",
            "tool": f"{watch_tool}.action",
            "status": "COMPLETED",
            "output": "x" * 400,
        }
        for i in range(4)
    ]
    with patch("eunice.models.prompt_builder.driver_container", custom_container):
        msgs = PromptBuilder.build_next_step_messages(
            loop_objective="Reply to person01",
            watch_tool=watch_tool,
            remaining_seconds=45,
            recent_steps=recent_steps,
            observation=large_obs,
        )
    assert len(msgs) == 2
    sys_msg = msgs[0]["content"]
    assert f'tool_name="{watch_tool}"' in sys_msg
    for other_tool in ("desktop", "web", "os", "gmail"):
        if other_tool != watch_tool:
            assert f'tool_name="{other_tool}"' not in sys_msg

    total_tokens = sum(TokenBudgetManager.estimate_tokens(m["content"]) for m in msgs)
    assert total_tokens < 1500, f"Loop prompt too large: {total_tokens} tokens"


# ---------------------------------------------------------------------------
# 3. Scoped Task Approval Leases & Strict CRITICAL Guard
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scoped_lease_auto_approves_elevated_and_audits():
    repo = _InMemoryTaskRepo()
    audit = _RecordingAuditRepo()
    driver = _FakeDriver(
        risk_map={
            ("desktop", "launch_or_focus"): RiskLevel.ELEVATED,
            ("desktop", "type_text"): RiskLevel.ELEVATED,
        }
    )
    orch = CognitiveOrchestrator(
        execution_driver=driver,
        policy_engine=PolicyEngine(strict_mode=True),
        task_repo=repo,
        audit_repo=audit,
    )
    task = _make_task(task_id="task-lease-1")
    await repo.save_task(task)
    step_outputs: Dict[int, Any] = {}

    step1 = TaskStep(
        task_id=task.task_id,
        order=1,
        description="Focus WhatsApp",
        action=StepAction(
            tool_name="desktop",
            action="launch_or_focus",
            parameters={"app_or_title": "WhatsApp"},
        ),
    )

    events1 = []
    async for ev in orch.append_and_execute_step(task, step1, step_outputs):
        events1.append(ev)
        if ev.event_type == EventType.APPROVAL_REQUIRED:
            orch.approval_gate.resolve(
                ConfirmationResponse(
                    request_id=ev.payload["request_id"],
                    approved=True,
                    grant_task_lease=True,
                    lease_duration_seconds=120,
                )
            )

    assert step1.status == StepStatus.COMPLETED
    assert sum(1 for e in events1 if e.event_type == EventType.APPROVAL_REQUIRED) == 1
    assert orch.policy_engine.get_active_lease(task.task_id) is not None

    # Second ELEVATED desktop step should execute with NO approval prompt
    step2 = TaskStep(
        task_id=task.task_id,
        order=2,
        description="Type reply",
        action=StepAction(
            tool_name="desktop",
            action="type_text",
            parameters={"text": "hello"},
        ),
    )
    events2 = [ev async for ev in orch.append_and_execute_step(task, step2, step_outputs)]
    assert step2.status == StepStatus.COMPLETED
    assert not any(e.event_type == EventType.APPROVAL_REQUIRED for e in events2)

    action_types = [entry["action_type"] for entry in audit.entries]
    assert "LIVE_APPROVAL" in action_types
    assert "LEASE_GRANTED" in action_types
    assert "SCOPED_LEASE" in action_types


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool_name", "action_name", "params"),
    [
        ("os", "delete_file", {"path": "temp_note.txt"}),
        ("gmail", "send_email", {"to": "a@b.com", "subject": "Hi", "body": "Hello"}),
    ],
)
async def test_critical_actions_always_require_confirmation_even_with_active_lease(
    tool_name: str,
    action_name: str,
    params: Dict[str, Any],
):
    repo = _InMemoryTaskRepo()
    audit = _RecordingAuditRepo()
    policy = PolicyEngine(strict_mode=True)
    policy.grant_lease(
        TaskApprovalLease(
            task_id="task-crit",
            allowed_tools=["os", "gmail", "desktop", "web"],
            max_risk=RiskLevel.ELEVATED,
            expires_at=time.time() + 300.0,
        )
    )

    crit_step = TaskStep(
        task_id="task-crit",
        order=1,
        description=f"Critical {tool_name}.{action_name}",
        action=StepAction(tool_name=tool_name, action=action_name, parameters=params),
        risk_level=RiskLevel.CRITICAL,
    )
    assert policy.requires_user_confirmation(crit_step, task_id="task-crit") is True

    driver = _FakeDriver(risk_map={(tool_name, action_name): RiskLevel.CRITICAL})
    orch = CognitiveOrchestrator(
        execution_driver=driver,
        policy_engine=policy,
        task_repo=repo,
        audit_repo=audit,
    )
    task = _make_task(task_id="task-crit")
    await repo.save_task(task)

    approval_prompts = 0
    async for ev in orch.append_and_execute_step(task, crit_step, {}):
        if ev.event_type == EventType.APPROVAL_REQUIRED:
            approval_prompts += 1
            orch.approval_gate.resolve(
                ConfirmationResponse(
                    request_id=ev.payload["request_id"],
                    approved=False,
                    rejection_reason="Denied critical action",
                )
            )

    assert approval_prompts == 1
    assert crit_step.status == StepStatus.FAILED
    assert "User denied" in (crit_step.error or "")
    assert not any(e["action_type"] == "SCOPED_LEASE" for e in audit.entries)


@pytest.mark.asyncio
async def test_lease_ttl_clamping_expiry_union_and_auto_revocation():
    policy = PolicyEngine(strict_mode=True)
    now = time.time()

    policy.grant_lease(
        TaskApprovalLease(
            task_id="task-u",
            allowed_tools=["Desktop"],
            expires_at=now + 30.0,
            granted_at=now,
        )
    )
    policy.grant_lease(
        TaskApprovalLease(
            task_id="task-u",
            allowed_tools=["desktop", "web"],
            expires_at=now + 90.0,
            granted_at=now + 5.0,
        )
    )
    active = policy.get_active_lease("task-u", now=now + 10.0)
    assert active is not None
    assert active.allowed_tools == ["Desktop", "web"]
    assert active.expires_at == now + 90.0

    # Expired lease returns None and is evicted
    assert policy.get_active_lease("task-u", now=now + 90.0) is None
    assert "task-u" not in policy._active_leases

    # Orchestrator TTL clamping (over-limit, negative, NaN, sub-1s)
    max_lease = float(settings.safety.max_lease_seconds)
    for bad_or_edge, expected_ttl in (
        (999999.0, max_lease),
        (-5.0, max_lease),
        (float("nan"), max_lease),
        (0.2, 1.0),
    ):
        repo = _InMemoryTaskRepo()
        orch = CognitiveOrchestrator(
            execution_driver=_FakeDriver({("desktop", "type_text"): RiskLevel.ELEVATED}),
            policy_engine=PolicyEngine(strict_mode=True),
            task_repo=repo,
        )
        t = _make_task(task_id=f"task-ttl-{bad_or_edge}")
        await repo.save_task(t)
        s = TaskStep(
            task_id=t.task_id,
            order=1,
            description="Type",
            action=StepAction(tool_name="desktop", action="type_text", parameters={"text": "x"}),
        )
        before = time.time()
        async for ev in orch.append_and_execute_step(t, s, {}):
            if ev.event_type == EventType.APPROVAL_REQUIRED:
                orch.approval_gate.resolve(
                    ConfirmationResponse(
                        request_id=ev.payload["request_id"],
                        approved=True,
                        grant_task_lease=True,
                        lease_duration_seconds=bad_or_edge,
                    )
                )
        lease = orch.policy_engine.get_active_lease(t.task_id)
        assert lease is not None
        assert lease.expires_at <= before + expected_ttl + 5.0
        assert lease.expires_at >= before + expected_ttl - 0.5

    # Auto-revocation on ContinuousTaskController completion and failure
    for fail_mode in (False, True):
        repo = _InMemoryTaskRepo()
        policy_end = PolicyEngine(strict_mode=True)
        orch_end = CognitiveOrchestrator(
            execution_driver=_FakeDriver(
                {("desktop", "inspect_window"): RiskLevel.SAFE},
                exec_handler=lambda a: ExecutionResult(success=True, output={"ok": True}),
            ),
            policy_engine=policy_end,
            task_repo=repo,
        )
        t_end = _make_task(task_id=f"task-end-{fail_mode}")
        await repo.save_task(t_end)
        policy_end.grant_lease(
            TaskApprovalLease(
                task_id=t_end.task_id,
                allowed_tools=["desktop"],
                expires_at=time.time() + 300.0,
            )
        )

        if fail_mode:
            t_end.steps.append(
                TaskStep(
                    task_id=t_end.task_id,
                    order=1,
                    description="Bad initial step",
                    action=StepAction(tool_name="desktop", action="click_element", parameters={}),
                )
            )
            orch_end._execution_driver = _FakeDriver(
                {("desktop", "click_element"): RiskLevel.ELEVATED},
                exec_handler=lambda a: ExecutionResult(success=False, error="failed"),
            )
            planner_end = SimpleNamespace(decide_next_step=AsyncMock())
        else:
            planner_end = SimpleNamespace(
                decide_next_step=AsyncMock(return_value={"status": "done", "summary": "Finished."})
            )

        ctrl = ContinuousTaskController(
            orchestrator=orch_end,
            task_repo=repo,
            planner=planner_end,  # type: ignore[arg-type]
            synthesizer=TaskResponseSynthesizer(llm_client=None),
        )
        spec = ContinuousGoalSpec(
            loop_objective="Finish",
            watch_tool="desktop",
            watch_target="WhatsApp",
            duration_seconds=5.0,
            poll_interval_seconds=0.01,
            max_iterations=3,
        )
        _ = [ev async for ev in ctrl.run(t_end, spec, "qwen3.5:4b", "conv-end")]
        assert policy_end.get_active_lease(t_end.task_id) is None
        expected_status = TaskStatus.FAILED if fail_mode else TaskStatus.COMPLETED
        assert t_end.status == expected_status


# ---------------------------------------------------------------------------
# 4. Instant Kill Switch / Cancellation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_kill_switch_during_poll_sleep_halts_and_revokes_lease():
    repo = _InMemoryTaskRepo()
    policy = PolicyEngine(strict_mode=True)
    driver = _FakeDriver(
        risk_map={("desktop", "inspect_window"): RiskLevel.SAFE},
        exec_handler=lambda a: ExecutionResult(success=True, output={"text": "same"}),
    )
    orch = CognitiveOrchestrator(execution_driver=driver, policy_engine=policy, task_repo=repo)
    task = _make_task(task_id="task-kill-sleep")
    await repo.save_task(task)
    policy.grant_lease(
        TaskApprovalLease(
            task_id=task.task_id,
            allowed_tools=["desktop"],
            expires_at=time.time() + 300.0,
        )
    )

    controller = ContinuousTaskController(
        orchestrator=orch,
        task_repo=repo,
        planner=SimpleNamespace(
            decide_next_step=AsyncMock(return_value={"status": "wait", "reason": "Waiting"})
        ),  # type: ignore[arg-type]
        synthesizer=TaskResponseSynthesizer(llm_client=None),
    )
    spec = ContinuousGoalSpec(
        loop_objective="Wait for reply",
        watch_tool="desktop",
        watch_target="WhatsApp",
        duration_seconds=60.0,
        poll_interval_seconds=15.0,
        max_iterations=10,
    )

    async def _cancel_soon():
        await asyncio.sleep(0.05)
        await orch.cancel_task(task.task_id)

    t0 = time.monotonic()
    cancel_coro = asyncio.create_task(_cancel_soon())
    _ = [ev async for ev in controller.run(task, spec, "qwen3.5:4b", "conv-kill")]
    await cancel_coro
    elapsed = time.monotonic() - t0

    assert elapsed < 2.0, f"Kill switch took too long during poll sleep: {elapsed:.2f}s"
    assert task.status == TaskStatus.CANCELLED
    persisted = await repo.get_task(task.task_id)
    assert persisted is not None and persisted.status == TaskStatus.CANCELLED
    assert policy.get_active_lease(task.task_id) is None


@pytest.mark.asyncio
async def test_kill_switch_during_approval_wait_halts_and_revokes_lease():
    repo = _InMemoryTaskRepo()
    policy = PolicyEngine(strict_mode=True)
    driver = _FakeDriver(
        risk_map={
            ("desktop", "inspect_window"): RiskLevel.SAFE,
            ("desktop", "type_text"): RiskLevel.ELEVATED,
        },
        exec_handler=lambda a: ExecutionResult(success=True, output={"text": "chat"}),
    )
    orch = CognitiveOrchestrator(execution_driver=driver, policy_engine=policy, task_repo=repo)
    task = _make_task(task_id="task-kill-approval")
    await repo.save_task(task)
    # Pre-existing lease for another tool family so task has an active lease when approval hits
    policy.grant_lease(
        TaskApprovalLease(
            task_id=task.task_id,
            allowed_tools=["web"],
            expires_at=time.time() + 300.0,
        )
    )

    controller = ContinuousTaskController(
        orchestrator=orch,
        task_repo=repo,
        planner=SimpleNamespace(
            decide_next_step=AsyncMock(
                return_value={
                    "status": "act",
                    "description": "Type reply",
                    "action": {
                        "tool_name": "desktop",
                        "action": "type_text",
                        "parameters": {"text": "hello"},
                    },
                }
            )
        ),  # type: ignore[arg-type]
        synthesizer=TaskResponseSynthesizer(llm_client=None),
    )
    spec = ContinuousGoalSpec(
        loop_objective="Send reply",
        watch_tool="desktop",
        watch_target="WhatsApp",
        duration_seconds=30.0,
        poll_interval_seconds=4.0,
        max_iterations=5,
    )

    events = []
    async for ev in controller.run(task, spec, "qwen3.5:4b", "conv-kill-app"):
        events.append(ev)
        if ev.event_type == EventType.APPROVAL_REQUIRED.value:
            await orch.cancel_task(task.task_id)

    assert task.status == TaskStatus.CANCELLED
    persisted = await repo.get_task(task.task_id)
    assert persisted is not None and persisted.status == TaskStatus.CANCELLED
    assert policy.get_active_lease(task.task_id) is None


# ---------------------------------------------------------------------------
# 5. Desktop Tail Inspection (R4)
# ---------------------------------------------------------------------------


class _FakeUIAElement:
    def __init__(self, control_type: str, name: str, auto_id: str = "", children=None) -> None:
        self.ControlTypeName = f"{control_type}Control"
        self.Name = name
        self.AutomationId = auto_id
        self.NativeWindowHandle = 12345
        self.IsOffscreen = False
        self.ProcessId = 4321
        self.ProcessName = "WhatsApp.exe"
        self._children = list(children or [])

    def GetChildren(self):
        return self._children


@pytest.mark.asyncio
async def test_desktop_inspect_window_prioritize_tail_preserves_edit_and_bottom_messages(monkeypatch):
    children = [_FakeUIAElement("Text", f"Old message {i}") for i in range(55)]
    children.extend(_FakeUIAElement("ListItem", f"Recent chat {i}") for i in range(55, 65))
    children.extend(_FakeUIAElement("Text", f"Latest incoming {i}") for i in range(65, 68))
    children.append(_FakeUIAElement("Edit", "Type a message", auto_id="composer_input"))
    children.append(_FakeUIAElement("Button", "Send", auto_id="send_button"))

    fake_win = _FakeUIAElement("Window", "WhatsApp", children=children)
    fake_root = SimpleNamespace(GetChildren=lambda: [fake_win])
    fake_uia = SimpleNamespace(GetRootControl=lambda: fake_root)

    monkeypatch.setattr(uia_driver, "uiautomation", fake_uia)
    connector = DesktopConnector()

    tail_res = await connector.execute(
        "inspect_window",
        {"window_title": "WhatsApp", "max_elements": 15, "prioritize_tail": True},
    )
    assert tail_res.success is True
    out = tail_res.output
    assert out["truncated"] is True
    assert out["count"] == 15
    names = [el["name"] for el in out["elements"]]
    assert "Type a message" in names
    assert "Send" in names
    assert "Latest incoming 67" in names
    assert "Old message 0" not in names
    assert [el["index"] for el in out["elements"]] == list(range(15))

    head_res = await connector.execute(
        "inspect_window",
        {"window_title": "WhatsApp", "max_elements": 15, "prioritize_tail": False},
    )
    assert head_res.success is True
    head_out = head_res.output
    assert head_out["truncated"] is True
    assert head_out["count"] == 15
    head_names = [el["name"] for el in head_out["elements"]]
    assert head_names == [f"Old message {i}" for i in range(15)]
    assert "Type a message" not in head_names


# ---------------------------------------------------------------------------
# 6. API & UI Lease Wiring
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_api_tasks_approval_and_cancel_wiring(monkeypatch):
    repo = _InMemoryTaskRepo()
    orch = CognitiveOrchestrator(
        execution_driver=_FakeDriver(),
        policy_engine=PolicyEngine(strict_mode=True),
        task_repo=repo,
    )
    svc = TaskManagerService(
        orchestrator=orch,
        task_repo=repo,
        llm_client=_SequenceLLM([]),  # type: ignore[arg-type]
    )
    monkeypatch.setattr(app_runtime, "task_service", svc)

    req = ConfirmationRequest(
        task_id="task-api-1",
        step_id="step-api-1",
        action_summary="Type text",
        command_details={"tool_name": "desktop", "action": "type_text", "parameters": {"text": "hi"}},
        risk_level=RiskLevel.ELEVATED,
    )
    orch.approval_gate.register_request(req)
    waiter = asyncio.create_task(orch.approval_gate.wait_for_approval(req.request_id))

    api_app = FastAPI()
    api_app.include_router(routes_tasks.router, prefix="/api")

    with TestClient(api_app) as client:
        res = client.post(
            "/api/tasks/approval",
            json={
                "request_id": req.request_id,
                "approved": True,
                "grant_task_lease": True,
                "lease_duration_seconds": 90,
            },
        )
        assert res.status_code == 200
        assert res.json()["approved"] is True

        conf_res = await waiter
        assert conf_res.approved is True
        assert conf_res.grant_task_lease is True
        assert conf_res.lease_duration_seconds == 90.0

        # Grant lease and test /api/tasks/{id}/cancel revokes it and marks CANCELLED
        t = _make_task(task_id="task-api-cancel")
        await repo.save_task(t)
        orch.policy_engine.grant_lease(
            TaskApprovalLease(
                task_id="task-api-cancel",
                allowed_tools=["desktop"],
                expires_at=time.time() + 120.0,
            )
        )
        cancel_res = client.post("/api/tasks/task-api-cancel/cancel")
        assert cancel_res.status_code == 200
        assert cancel_res.json() == {"status": "cancelled", "task_id": "task-api-cancel"}
        assert orch.policy_engine.get_active_lease("task-api-cancel") is None
        persisted = await repo.get_task("task-api-cancel")
        assert persisted is not None and persisted.status == TaskStatus.CANCELLED


def test_ui_approval_lease_static_wiring():
    frontend_src = EUNICE_DIR / "frontend" / "src"
    approval_tsx = (frontend_src / "components" / "ApprovalModal.tsx").read_text(encoding="utf-8")
    api_ts = (frontend_src / "services" / "api.ts").read_text(encoding="utf-8")
    store_tsx = (frontend_src / "state" / "useEuniceStore.tsx").read_text(encoding="utf-8")

    assert 'id="approval-lease-wrap"' in approval_tsx
    assert 'id="approval-lease-checkbox"' in approval_tsx
    assert "isCritical" in approval_tsx
    assert "sched-preview-" in approval_tsx
    assert "allowLease" in approval_tsx
    assert "resolveApproval(true, '', grantLease)" in approval_tsx
    assert "resolveApproval(false, reason, false)" in approval_tsx

    assert "grant_task_lease" in store_tsx
    assert "grant_task_lease" in api_ts
    assert "lease_duration_seconds" in api_ts
    assert "EXPLICIT_TASK_RE" in api_ts


# ---------------------------------------------------------------------------
# 7. 100% Offline LLM Guarantee
# ---------------------------------------------------------------------------


def test_offline_llm_guarantee_zero_cloud_sdks_or_endpoints():
    forbidden_tokens = (
        "api.openai.com",
        "openai",
        "anthropic",
        "api.anthropic.com",
        "generativelanguage.googleapis.com",
        "groq",
        "openrouter",
        "together",
        "cohere",
        "bedrock",
        "gemini",
    )
    for folder_name in ("models", "core"):
        folder = EUNICE_DIR / folder_name
        for py_file in folder.rglob("*.py"):
            content = py_file.read_text(encoding="utf-8").lower()
            for token in forbidden_tokens:
                assert token not in content, (
                    f"Forbidden cloud LLM reference '{token}' found in {py_file}"
                )

    client = OllamaClient()
    assert client.base_url == settings.secrets.ollama_base_url.rstrip("/")
    assert client.base_url.startswith("http://127.0.0.1") or client.base_url.startswith("http://localhost")


# ---------------------------------------------------------------------------
# 8. Live Local Ollama (qwen3.5:4b) Integration Test
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_live_ollama_hybrid_planning_and_next_step():
    client = OllamaClient()
    if not await client.is_healthy():
        pytest.skip("Local Ollama daemon is not reachable at settings.secrets.ollama_base_url")

    models = await client.list_models()
    target_model = "qwen3.5:4b"
    if target_model not in models:
        pytest.skip(f"Local Ollama model '{target_model}' not installed (installed: {models})")

    planner = GoalPlanner(llm_client=client)

    dag_outcome = await planner.plan_goal(
        goal="Check my laptop CPU and RAM usage",
        conversation_id="live-ollama-dag",
        model_name=target_model,
        include_history=False,
    )
    assert dag_outcome.error_message is None, f"DAG planning error: {dag_outcome.error_message}"
    assert dag_outcome.task is not None
    assert len(dag_outcome.task.steps) >= 1
    assert dag_outcome.continuous_spec is None

    cont_outcome = await planner.plan_goal(
        goal="Open WhatsApp, find person01, say hi, and keep chatting for 1 minute",
        conversation_id="live-ollama-cont",
        model_name=target_model,
        include_history=False,
    )
    assert cont_outcome.error_message is None, f"Continuous planning error: {cont_outcome.error_message}"
    assert cont_outcome.task is not None
    assert cont_outcome.continuous_spec is not None
    assert cont_outcome.continuous_spec.mode == ExecutionMode.CONTINUOUS
    assert 5.0 <= cont_outcome.continuous_spec.duration_seconds <= float(settings.safety.max_continuous_seconds)
    assert 3.0 <= cont_outcome.continuous_spec.poll_interval_seconds <= 30.0

    decision = await planner.decide_next_step(
        loop_objective="Reply politely to person01 on WhatsApp",
        watch_tool="desktop",
        remaining_seconds=45,
        recent_steps=[],
        observation={
            "window_title": "WhatsApp",
            "elements": [
                {"index": 0, "type": "Text", "name": "person01: Hey, are you free today?"},
                {"index": 1, "type": "Edit", "name": "Type a message"},
                {"index": 2, "type": "Button", "name": "Send"},
            ],
        },
        model_name=target_model,
    )
    assert isinstance(decision, dict)
    assert decision.get("status") in {"act", "wait", "done"}
    if decision["status"] == "act":
        assert isinstance(decision.get("action"), dict)
        assert str(decision["action"].get("action") or "").strip() != ""
