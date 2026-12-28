"""Physical state validation confirming actions succeeded on disk/OS."""
import os
from eunice.core.schemas.contracts import ExecutionResult, StepAction


class ActionVerifier:
    """Verifies real-world outcomes of completed step actions."""

    @staticmethod
    def verify_step(action: StepAction, result: ExecutionResult) -> bool:
        if not result.success:
            return False

        action_name = (action.action or "").strip().lower()
        if "write_file" in action_name or "create_file" in action_name:
            out = result.output if isinstance(result.output, dict) else {}
            params = action.parameters if isinstance(action.parameters, dict) else {}
            file_path = (
                out.get("resolved_path")
                or out.get("path")
                or params.get("file_path")
                or params.get("path")
            )
            if not file_path:
                return False
            return os.path.exists(os.path.abspath(str(file_path)))

        return True
