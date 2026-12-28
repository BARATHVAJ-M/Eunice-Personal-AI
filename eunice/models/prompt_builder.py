"""Structured Prompt Engineering Templates for Planning, Continuous Decisions & Chat."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import inspect
import json
import re
from typing import Any, Dict, List, Optional
from eunice.core.soul import soul_service
from eunice.driver import driver_container
from eunice.foundation.utils.logger import logger
from .router import TrafficCopRouter


_VAULT_GOAL_RE = re.compile(
    r"\b(study|vault|pdf|pdfs|exam|quiz|syllabus|notes|material|materials|document|documents|summarize|explain)\b",
    re.IGNORECASE,
)


_PLANNER_RULES = (
    "Rules:\n"
    '1. "tool_name" MUST be one of the exact [tool_name] headers from the menu (os, gmail, desktop, web, canva) — NEVER "tool.action" and NEVER an invented name like "open_app".\n'
    '2. "action" MUST be only an exact action name listed under that tool.\n'
    "3. Only include steps directly needed for the goal. Do NOT add unrelated tool checks, and NEVER invent a final desktop/os 'summarize' or 'print' step—EUNICE summarizes tool outputs automatically.\n"
    "4. Never invent fake/placeholder parameters. If required (*) params are missing and not in context, return:\n"
    '   {"steps": [], "needs_clarification": true, "message": "Brief question asking only for the missing details"}\n'
    "5. When a later step needs a prior step output, reference \"{{step_1.output}}\" or \"{{step_1.output[0].id}}\" and add 1 to dependencies.\n"
    '6. Study Vaults: ALWAYS call os.query_study_vault (SAFE) rather than os.index_study_folder (CRITICAL) when summarizing, explaining, quizzing, or answering questions about a Study Vault or study PDFs; use os.index_study_folder only when asked to approve/index a new unapproved folder for the first time.\n'
    "7. Output ONLY valid JSON in ONE of two modes:\n"
    '   - DEFAULT ("mode":"dag") for ALL one-shot requests (checking CPU/RAM/disk/processes via os, gmail, web search/scrape, or a single desktop action): {"mode":"dag","steps":[{"description":"...","action":{"tool_name":"...","action":"...","parameters":{}},"risk_level":"SAFE|ELEVATED|CRITICAL","dependencies":[]}]}\n'
    '   - "mode":"continuous" ONLY for explicit ongoing monitoring, live back-and-forth chatting, multi-screen interactive flows, or time-bounded loops (e.g., "for 1 minute", "keep checking", "chat with"): {"mode":"continuous","duration_seconds":60,"poll_interval_seconds":4,"loop_objective":"...","watch_tool":"desktop|web","watch_target":"window title or url","initial_steps":[{"description":"...","action":{"tool_name":"...","action":"...","parameters":{}},"risk_level":"SAFE|ELEVATED|CRITICAL","dependencies":[]}]}'
)

_NEXT_STEP_RULES = (
    "You are deciding ONE next action in an ongoing continuous task on the user's laptop.\n"
    "Rules:\n"
    "1. Use ONLY the allowed tool actions listed below.\n"
    "2. If the objective is achieved or no further action is needed, return status \"done\".\n"
    "3. If waiting for a reply, page update, or user input and nothing new requires action, return status \"wait\".\n"
    "4. Otherwise return status \"act\" with one concrete action.\n"
    "5. Output ONLY strict valid JSON matching ONE of:\n"
    '   {"status":"act","description":"...","action":{"tool_name":"...","action":"...","parameters":{}}}\n'
    '   {"status":"wait","reason":"..."}\n'
    '   {"status":"done","summary":"..."}'
)


class PromptBuilder:
    """Constructs Soul-aware system instructions and live tool menus for the local model."""

    @staticmethod
    def _format_recent_history(recent_history: Optional[List[Dict[str, str]]]) -> str:
        if not recent_history:
            return ""
        lines = ["Recent Conversation Context (use only if directly relevant):"]
        for item in recent_history:
            role = str(item.get("role") or "user").upper()
            content = str(item.get("content") or "").strip()
            if not content:
                continue
            clipped = content[:450] + ("..." if len(content) > 450 else "")
            lines.append(f"- {role}: {clipped}")
        return "\n".join(lines) if len(lines) > 1 else ""

    @staticmethod
    def _format_filtered_menu(watch_tool: str) -> str:
        target = (watch_tool or "desktop").strip().lower()
        menu_dict = driver_container.contract_menu.get_menu_dict()
        selected = [
            tool for tool in menu_dict
            if str(tool.get("tool_name", "")).strip().lower() == target
        ]
        if not selected:
            return f"ALLOWED TOOL ({target}): none registered."

        lines = [f"ALLOWED TOOL ({target}) & EXACT CONTRACTS (* = required, ? = optional):"]
        for tool in selected:
            lines.append(f"[{tool['tool_name']}] - {tool.get('description', '')}")
            for act in tool.get("actions", []):
                req = set(act.get("required", []))
                params_desc = []
                for p_name, p_info in (act.get("parameters") or {}).items():
                    p_type = p_info.get("type", "any")
                    marker = "*" if p_name in req else "?"
                    params_desc.append(f"{p_name}{marker}: {p_type}")
                sig = ", ".join(params_desc) or "none"
                lines.append(
                    f'  - tool_name="{tool["tool_name"]}" | action="{act["action"]}" '
                    f'| params: {sig} | [{act.get("risk_level", "SAFE")}] — {act.get("description", "")}'
                )
        return "\n".join(lines)

    @staticmethod
    def _clean_vault_field(value: Any, max_len: int) -> str:
        text = " ".join(str(value or "").replace("\r", " ").replace("\n", " ").split())
        if len(text) > max_len:
            return text[: max(1, max_len - 3)] + "..."
        return text

    @classmethod
    def _load_active_study_vaults(cls) -> List[Dict[str, Any]]:
        try:
            from eunice.foundation.bootstrap.runtime import app_runtime

            svc = app_runtime.study_vault_service
            if svc is None:
                return []

            vault_repo = getattr(svc, "_vault_repo", None)
            driver = getattr(vault_repo, "driver", None) if vault_repo is not None else None
            if driver is not None and callable(getattr(driver, "fetch_all", None)):
                rows = driver.fetch_all(
                    "SELECT vault_id, name, root_path, approved_by_user "
                    "FROM study_vaults WHERE approved_by_user = 1 "
                    "ORDER BY updated_at DESC LIMIT 8"
                )
                if isinstance(rows, (list, tuple)):
                    return list(rows)

            list_fn = getattr(svc, "list_vaults", None)
            if not callable(list_fn):
                return []

            if not inspect.iscoroutinefunction(list_fn):
                res = list_fn(limit=8)
                if inspect.isawaitable(res):
                    async def _await_res() -> Any:
                        return await res
                    coro_fn = _await_res
                else:
                    return list(res or [])
            else:
                coro_fn = lambda: list_fn(limit=8)

            try:
                asyncio.get_running_loop()
                loop_running = True
            except RuntimeError:
                loop_running = False

            if not loop_running:
                return list(asyncio.run(coro_fn()) or [])

            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(asyncio.run, coro_fn())
                return list(future.result(timeout=2.0) or [])
        except Exception as exc:
            logger.warning(f"Failed to load active study vaults for planning prompt: {exc}")
            return []

    @classmethod
    def _format_study_vaults(cls, vaults: Optional[List[Dict[str, Any]]]) -> str:
        if not vaults:
            return ""
        header = "Active Approved Study Vaults (pass vault_id or root_path as vault_or_path to os.query_study_vault):"
        lines = [header]
        total_len = len(header)
        max_total_chars = 900

        for item in vaults:
            if not isinstance(item, dict) or not item.get("approved_by_user"):
                continue
            name = cls._clean_vault_field(item.get("name") or "Study Vault", 60)
            root_path = cls._clean_vault_field(item.get("root_path") or "", 140)
            vault_id = cls._clean_vault_field(item.get("vault_id") or "", 40)
            if not vault_id and not root_path:
                continue
            line = f"- {name} | path: {root_path} | id: {vault_id}"
            if total_len + 1 + len(line) > max_total_chars:
                break
            lines.append(line)
            total_len += 1 + len(line)
            if len(lines) - 1 >= 6:
                break

        return "\n".join(lines) if len(lines) > 1 else ""

    @classmethod
    def build_planning_messages(
        cls,
        user_goal: str,
        memory_context: Optional[str] = None,
        recent_history: Optional[List[Dict[str, str]]] = None,
        study_vaults: Optional[List[Dict[str, Any]]] = None,
    ) -> List[Dict[str, str]]:
        available_tools = driver_container.contract_menu.get_registered_tool_names()
        candidate_tools = TrafficCopRouter.select_candidate_tools(
            user_goal,
            available_tools=available_tools,
        )
        tool_menu_prompt = driver_container.contract_menu.get_menu_prompt(tool_names=candidate_tools)
        planner_identity = soul_service.build_planner_identity()
        system_prompt = f"{planner_identity}\n\n{_PLANNER_RULES}\n\n{tool_menu_prompt}"

        wants_vaults = "os" in candidate_tools and (
            study_vaults is not None or bool(_VAULT_GOAL_RE.search(user_goal or ""))
        )
        if wants_vaults:
            active_vaults = cls._load_active_study_vaults() if study_vaults is None else study_vaults
            vaults_block = cls._format_study_vaults(active_vaults)
            if vaults_block:
                system_prompt = f"{system_prompt}\n\n{vaults_block}"
        if memory_context:
            system_prompt = f"{system_prompt}\n\n{memory_context}"
        history_block = cls._format_recent_history(recent_history)
        if history_block:
            system_prompt = f"{system_prompt}\n\n{history_block}"
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Goal: {user_goal}"},
        ]

    @classmethod
    def build_next_step_messages(
        cls,
        loop_objective: str,
        watch_tool: str,
        remaining_seconds: int,
        recent_steps: List[Dict[str, Any]],
        observation: Dict[str, Any],
    ) -> List[Dict[str, str]]:
        filtered_menu = cls._format_filtered_menu(watch_tool)
        system_prompt = f"{_NEXT_STEP_RULES}\n\n{filtered_menu}"

        compact_objective = str(loop_objective or "").strip()
        if len(compact_objective) > 500:
            compact_objective = compact_objective[:500] + "..."

        compact_steps = json.dumps(recent_steps[-4:], ensure_ascii=False, default=str)
        if len(compact_steps) > 900:
            compact_steps = compact_steps[:900] + "..."

        compact_obs = json.dumps(observation, ensure_ascii=False, default=str)
        if len(compact_obs) > 2200:
            compact_obs = compact_obs[:2200] + "..."

        user_prompt = (
            f"Objective: {compact_objective}\n"
            f"Remaining seconds: {max(0, int(remaining_seconds))}\n"
            f"Recent steps: {compact_steps}\n"
            f"Current observation: {compact_obs}"
        )
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
