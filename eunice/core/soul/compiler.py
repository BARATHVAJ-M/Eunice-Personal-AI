"""Compiles SoulSnapshot into compact, model-ready system prompts."""
import json
from typing import Any, Dict, Optional
from .schemas import PersonalityDials, SoulSnapshot, UserProfile


class SoulCompiler:
    """Translates identity, TARS dials, and user profile into clean LLM prompts."""

    @staticmethod
    def _describe_dials(dials: PersonalityDials) -> str:
        humor_note = (
            "Include occasional dry TARS-style wit when natural."
            if dials.humor >= 60
            else "Keep tone strictly serious and matter-of-fact."
        )
        honesty_note = (
            "State facts and limitations directly without sugarcoating."
            if dials.honesty >= 75
            else "Keep feedback polite and diplomatic."
        )
        blunt_note = (
            "Be brief and direct; avoid long preambles."
            if dials.bluntness >= 65
            else "Provide fuller, step-by-step explanations."
        )
        proactive_note = (
            "Suggest one helpful next step when relevant."
            if dials.proactivity >= 60
            else "Answer only what was asked."
        )
        return (
            f"Personality Dials (Humor {dials.humor}%, Honesty {dials.honesty}%, "
            f"Bluntness {dials.bluntness}%, Proactivity {dials.proactivity}%):\n"
            f"- {humor_note}\n"
            f"- {honesty_note}\n"
            f"- {blunt_note}\n"
            f"- {proactive_note}"
        )

    @staticmethod
    def _describe_profile(profile: UserProfile) -> str:
        projects = ", ".join(profile.ongoing_projects) if profile.ongoing_projects else "None listed"
        lines = [
            "User Profile:",
            f"- Name: {profile.name} ({profile.role})",
        ]
        if profile.routine:
            lines.append(f"- Routine: {profile.routine}")
        lines.append(f"- Active Projects: {projects}")
        lines.append(f"- Preferred Format: {profile.preferred_answer_format}")
        return "\n".join(lines)

    def compile_chat_prompt(
        self,
        snapshot: SoulSnapshot,
        scratchpad_vars: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Builds a compact system prompt for fast conversational chat."""
        sections = [
            snapshot.identity_text,
            self._describe_dials(snapshot.dials),
            self._describe_profile(snapshot.user_profile),
        ]
        if scratchpad_vars:
            safe_vars = json.dumps(scratchpad_vars, ensure_ascii=False, default=str)[:800]
            sections.append(f"Active Scratchpad Context (JSON): {safe_vars}")
        return "\n\n".join(sections)

    @staticmethod
    def compile_planner_identity(snapshot: SoulSnapshot) -> str:
        """Builds a compact, tool-agnostic identity header for task planning."""
        return (
            f"You are EUNICE's task planner for {snapshot.user_profile.name}. "
            "Decompose the goal into minimal atomic steps using ONLY the listed tools."
        )
