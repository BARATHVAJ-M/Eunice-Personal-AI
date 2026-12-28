"""Pattern scanner identifying high-risk and destructive commands."""
import re
from eunice.core.schemas.contracts import RiskLevel, StepAction


class RiskEvaluator:
    """Evaluates risk tier of proposed step actions."""

    CRITICAL_PATTERNS = [
        # Destructive recursive/forced file removal with real whitespace boundaries
        r"(?is)\b(?:rmdir|rm|del|remove-item)\b[^\n;|&]*(?:\s|['\"])(?:-r|-rf|-fr|-recurse|-force|/s|/q)(?=\s|$)",
        # Disk partitioning, registry edits, or machine shutdown/reboot
        r"(?is)(?:^|[\s;|&])(?:format\s+[a-z]:|diskpart|fdisk|reg\s+(?:delete|add)|shutdown|restart-computer|stop-computer)\b",
        # Destructive SQL statements
        r"(?is)\b(?:drop\s+(?:database|table)|truncate\s+table)\b",
    ]

    @classmethod
    def evaluate(cls, action: StepAction) -> RiskLevel:
        tool = action.tool_name.lower()
        method = action.action.lower()
        params_str = str(action.parameters or "").lower()

        for pattern in cls.CRITICAL_PATTERNS:
            if re.search(pattern, params_str):
                return RiskLevel.CRITICAL

        if "delete" in method or "remove" in method or "kill" in method:
            return RiskLevel.CRITICAL

        if tool == "os" and method == "index_study_folder":
            return RiskLevel.CRITICAL

        if tool == "terminal" or (tool == "os" and method == "run_command"):
            return RiskLevel.ELEVATED

        if tool == "desktop" and method in ("launch_or_focus", "click_element", "type_text", "press_hotkey"):
            return RiskLevel.ELEVATED

        if tool == "web" and method in ("scrape_url", "browse_open", "browse_act"):
            return RiskLevel.ELEVATED

        if tool == "gmail":
            if "send" in method:
                return RiskLevel.CRITICAL
            if method == "call_tool":
                mcp_tool = str((action.parameters or {}).get("tool_name") or "").strip().lower()
                if mcp_tool in ("send_email", "delete_email", "batch_delete_emails", "delete_label", "delete_filter"):
                    return RiskLevel.CRITICAL
                return RiskLevel.ELEVATED

        if tool == "canva" and method in ("generate_design", "export_design", "call_tool"):
            return RiskLevel.ELEVATED

        if "write" in method or "create" in method or "modify" in method:
            return RiskLevel.ELEVATED

        return RiskLevel.SAFE
