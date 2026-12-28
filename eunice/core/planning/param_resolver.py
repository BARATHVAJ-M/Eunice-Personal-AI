"""Safe Parameter Resolver for Multi-Step Output Interpolation ({{step_N.output...}})."""
import json
import re
from typing import Any, Dict

_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*step_(\d+)\.output((?:\.[A-Za-z_][A-Za-z0-9_]*|\[\d+\])*)\s*\}\}"
)
_PATH_TOKEN_RE = re.compile(r"\.([A-Za-z_][A-Za-z0-9_]*)|\[(\d+)\]")


def _traverse_output(step_num: int, root_value: Any, path_expr: str) -> Any:
    cur = root_value
    if not path_expr:
        return cur

    for key, index_str in _PATH_TOKEN_RE.findall(path_expr):
        if key:
            if not isinstance(cur, dict) or key not in cur:
                raise ValueError(f"Step {step_num} output has no field '{key}'.")
            cur = cur[key]
        else:
            idx = int(index_str)
            if isinstance(cur, dict):
                for wrapper_key in ("designs", "emails", "items", "files", "matches", "entries"):
                    if isinstance(cur.get(wrapper_key), list):
                        cur = cur[wrapper_key]
                        break
            if not isinstance(cur, (list, tuple)):
                raise ValueError(f"Step {step_num} output is not a list; cannot index [{idx}].")
            if len(cur) == 0:
                raise ValueError(f"Step {step_num} returned 0 items, so index [{idx}] does not exist.")
            if idx < 0 or idx >= len(cur):
                raise ValueError(
                    f"Step {step_num} output index [{idx}] out of range (only {len(cur)} item(s) returned)."
                )
            cur = cur[idx]
    return cur


def _lookup_placeholder(match: re.Match, step_outputs: Dict[int, Any]) -> Any:
    step_num = int(match.group(1))
    path_expr = match.group(2) or ""
    if step_num not in step_outputs:
        raise ValueError(f"Referenced output from step {step_num}, which has not completed yet.")
    return _traverse_output(step_num, step_outputs[step_num], path_expr)


def _resolve_value(val: Any, step_outputs: Dict[int, Any]) -> Any:
    if isinstance(val, dict):
        return {k: _resolve_value(v, step_outputs) for k, v in val.items()}
    if isinstance(val, list):
        return [_resolve_value(item, step_outputs) for item in val]
    if not isinstance(val, str) or "{{step_" not in val:
        return val

    exact = _PLACEHOLDER_RE.fullmatch(val.strip())
    if exact:
        return _lookup_placeholder(exact, step_outputs)

    def _replace(m: re.Match) -> str:
        resolved = _lookup_placeholder(m, step_outputs)
        if isinstance(resolved, (dict, list)):
            return json.dumps(resolved, ensure_ascii=False)
        return str(resolved)

    return _PLACEHOLDER_RE.sub(_replace, val)


def resolve_step_parameters(
    parameters: Dict[str, Any],
    step_outputs: Dict[int, Any],
) -> Dict[str, Any]:
    """Resolves {{step_N.output...}} references cleanly before step dispatch."""
    if not isinstance(parameters, dict) or not parameters or not step_outputs:
        return dict(parameters or {})
    return _resolve_value(parameters, step_outputs)
