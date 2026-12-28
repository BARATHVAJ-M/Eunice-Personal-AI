"""Canva MCP App Connector exposing Canva design tools safely inside EUNICE."""
import asyncio
import re
from typing import Any, Dict, List, Optional, Tuple

from eunice.core.schemas.contracts import RiskLevel
from eunice.execution.core.base import ActionSpec, DeclarativeConnector
from eunice.foundation.config import settings
from .auth import CanvaOAuthManager
from .client import CanvaMCPClient
from .schemas import (
    CallCanvaToolInput,
    ExportDesignInput,
    GenerateDesignInput,
    GetDesignInput,
    ListCanvaToolsInput,
    SearchDesignsInput,
)


_EXACT_CANVA_FORMATS = {
    "instagram post": "Instagram Post",
    "presentation": "Presentation",
    "flyer (landscape a4)": "Flyer (Landscape A4)",
    "flyer (portrait a4)": "Flyer (Portrait A4)",
    "poster (portrait a4)": "Poster (Portrait A4)",
    "poster (landscape a4)": "Poster (Landscape A4)",
    "whiteboard": "Whiteboard",
    "doc": "Doc",
}


class CanvaMCPConnector(DeclarativeConnector):
    """Connects EUNICE to Canva's remote MCP server under OAuth2 PKCE + Approval Shield."""

    def __init__(
        self,
        auth: Optional[CanvaOAuthManager] = None,
        client: Optional[CanvaMCPClient] = None,
    ):
        self.auth = auth or CanvaOAuthManager()
        self.client = client or CanvaMCPClient(auth=self.auth)
        super().__init__({
            "list_tools": ActionSpec(
                schema=ListCanvaToolsInput,
                handler=self._list_tools,
                risk_level=RiskLevel.SAFE,
                description="Lists live tools exposed by the connected Canva MCP server.",
                is_async=True,
            ),
            "search_designs": ActionSpec(
                schema=SearchDesignsInput,
                handler=self._search_designs,
                risk_level=RiskLevel.SAFE,
                description=(
                    "Searches Canva designs by keyword/title (or '' to list recent designs). "
                    "Use this FIRST to check if a design exists and obtain its design_id/edit_url."
                ),
                is_async=True,
            ),
            "get_design": ActionSpec(
                schema=GetDesignInput,
                handler=self._get_design,
                risk_level=RiskLevel.SAFE,
                description=(
                    "Reads one design using its exact Canva design_id (starts with 'D', e.g., 'DAHe8Byew0M') or Canva URL."
                ),
                is_async=True,
            ),
            "generate_design": ActionSpec(
                schema=GenerateDesignInput,
                handler=self._generate_design,
                risk_level=RiskLevel.ELEVATED,
                description="Generates a new Canva design from a prompt (returns edit URL).",
                is_async=True,
            ),
            "export_design": ActionSpec(
                schema=ExportDesignInput,
                handler=self._export_design,
                risk_level=RiskLevel.ELEVATED,
                description="Exports a Canva design as PNG, PDF, or JPG.",
                is_async=True,
            ),
            "call_tool": ActionSpec(
                schema=CallCanvaToolInput,
                handler=self._call_tool,
                risk_level=RiskLevel.ELEVATED,
                description="Calls any live Canva MCP tool by name with JSON arguments.",
                is_async=True,
            ),
        })

    @property
    def name(self) -> str:
        return "canva"

    @property
    def description(self) -> str:
        return "Manages Canva designs via remote Canva MCP (search, generate, export, and custom MCP tools)."

    def pre_execute_check(self) -> Optional[str]:
        if not self.auth.is_configured():
            return (
                "Canva MCP credentials are missing. Set CANVA_CLIENT_ID, CANVA_CLIENT_SECRET, "
                "and CANVA_REDIRECT_URI in .env."
            )
        if not self.auth.has_token():
            return (
                "Canva account is not authorized yet. Open http://127.0.0.1:8000/api/mcp/canva/login "
                "in your browser to connect your Canva account."
            )
        return None

    def format_error(self, exc: Exception) -> str:
        return f"Canva MCP Error: {settings.mask_secret(str(exc))}"

    @staticmethod
    def _match_tool_name(tools: List[Dict[str, Any]], candidates: Tuple[str, ...]) -> Optional[Dict[str, Any]]:
        by_norm = {
            str(t.get("name", "")).strip().lower().replace("_", "-"): t
            for t in tools
            if isinstance(t, dict) and t.get("name")
        }
        for cand in candidates:
            norm = cand.strip().lower().replace("_", "-")
            if norm in by_norm:
                return by_norm[norm]
        for cand in candidates:
            norm = cand.strip().lower().replace("_", "-")
            for tool_norm, tool_obj in by_norm.items():
                if norm in tool_norm:
                    return tool_obj
        return None

    @staticmethod
    def _build_args_from_schema(tool_obj: Dict[str, Any], preferred: Dict[str, Any]) -> Dict[str, Any]:
        schema = tool_obj.get("inputSchema") or {}
        props = schema.get("properties") if isinstance(schema, dict) else None
        if not isinstance(props, dict) or not props:
            return {k: v for k, v in preferred.items() if v is not None and v != ""}
        filtered: Dict[str, Any] = {}
        for k, v in preferred.items():
            if k in props and v is not None and v != "":
                filtered[k] = v
        return filtered or {k: v for k, v in preferred.items() if v is not None and v != ""}

    async def _list_tools(self, params: ListCanvaToolsInput) -> Dict[str, Any]:
        tools = await self.client.list_tools(force_refresh=params.refresh)
        return {
            "count": len(tools),
            "tools": [
                {
                    "name": t.get("name"),
                    "description": str(t.get("description") or "")[:180],
                }
                for t in tools
            ],
        }

    async def _search_designs(self, params: SearchDesignsInput) -> Dict[str, Any]:
        tools = await self.client.list_tools()
        tool_obj = self._match_tool_name(tools, ("search-designs", "search-items", "list-designs"))
        if not tool_obj:
            raise RuntimeError(
                f"No search-designs tool found on Canva MCP. Available: {[t.get('name') for t in tools]}"
            )
        preferred: Dict[str, Any] = {
            "limit": params.limit,
            "user_intent": f"Search Canva designs: {params.query or 'all'}"[:250],
        }
        if params.query.strip():
            preferred["query"] = params.query.strip()
            preferred["sort_by"] = "relevance"
        args = self._build_args_from_schema(tool_obj, preferred)
        res = await self.client.call_tool(str(tool_obj["name"]), args)
        data = res.get("data") if isinstance(res, dict) and isinstance(res.get("data"), dict) else None
        if data is not None and isinstance(data.get("items"), list):
            items = data["items"]
            compact_designs = []
            for item in items:
                if isinstance(item, dict):
                    compact_designs.append({
                        k: item[k]
                        for k in ("id", "design_id", "title", "url", "edit_url", "page_count", "created_at", "updated_at")
                        if item.get(k) not in (None, "")
                    })
                else:
                    compact_designs.append(item)
            return {
                "tool": res.get("tool", tool_obj["name"]),
                "count": len(compact_designs),
                "designs": compact_designs,
            }
        return res

    async def _get_design(self, params: GetDesignInput) -> Dict[str, Any]:
        target = params.design_id.strip()
        is_canva_id = bool(re.match(r"^D[A-Za-z0-9_-]{8,}$", target))
        is_canva_url = "canva.com/" in target.lower()
        if not is_canva_id and not is_canva_url:
            # Model passed a design title/keyword instead of a Canva ID; resolve cleanly via search_designs
            return await self._search_designs(SearchDesignsInput(query=target, limit=5))

        tools = await self.client.list_tools()
        tool_obj = self._match_tool_name(tools, ("read-design", "get-design", "get-design-metadata"))
        if not tool_obj:
            raise RuntimeError(
                f"No read-design tool found on Canva MCP. Available: {[t.get('name') for t in tools]}"
            )
        args = self._build_args_from_schema(
            tool_obj,
            {
                "design_id": target,
                "designId": target,
                "id": target,
                "user_intent": f"Read metadata and content for design {target}"[:250],
            },
        )
        res = await self.client.call_tool(str(tool_obj["name"]), args)
        if isinstance(res, dict) and isinstance(res.get("data"), dict):
            meta = res["data"].get("design_metadata")
            if isinstance(meta, dict):
                out = dict(res)
                if meta.get("design_id") or meta.get("id"):
                    out["design_id"] = meta.get("design_id") or meta.get("id")
                if meta.get("title"):
                    out["title"] = meta["title"]
                if meta.get("url") or meta.get("edit_url"):
                    out["edit_url"] = meta.get("url") or meta.get("edit_url")
                return out
        return res

    async def _generate_design(self, params: GenerateDesignInput) -> Dict[str, Any]:
        tools = await self.client.list_tools()
        tool_obj = self._match_tool_name(
            tools,
            ("create-design", "generate-design", "create-design-from-candidate"),
        )
        if not tool_obj:
            raise RuntimeError(
                f"No create-design tool found on Canva MCP. Available: {[t.get('name') for t in tools]}"
            )
        prompt_text = params.prompt.strip()
        raw_dtype = (params.design_type or "").strip()
        exact_format = _EXACT_CANVA_FORMATS.get(raw_dtype.lower())
        if raw_dtype and not exact_format and raw_dtype.lower() not in ("auto", "poster") and raw_dtype.lower() not in prompt_text.lower():
            prompt_text = f"{prompt_text} (Format: {raw_dtype})"

        preferred: Dict[str, Any] = {
            "brief": prompt_text,
            "query": prompt_text,
            "prompt": prompt_text,
            "user_intent": f"Create a Canva design: {prompt_text}"[:250],
        }
        if exact_format:
            preferred["format"] = exact_format
        args = self._build_args_from_schema(tool_obj, preferred)
        res = await self.client.call_tool(str(tool_obj["name"]), args)

        # Canva's create-design returns an async job (job_id + continuation_token) inside res["data"]; poll to completion
        async_tool = self._match_tool_name(tools, ("get-create-design-async-job", "get-design-generation-job"))
        if async_tool and isinstance(res, dict):
            for _ in range(25):
                payload = res.get("data") if isinstance(res.get("data"), dict) else res
                job_id = payload.get("job_id") or payload.get("jobId")
                cont = payload.get("continuation_token") or payload.get("continuationToken")
                status_val = str(payload.get("status") or "").lower()
                if not (job_id and cont) or status_val in ("success", "succeeded", "completed", "failed", "error"):
                    break
                await asyncio.sleep(1.5)
                poll_args = self._build_args_from_schema(
                    async_tool,
                    {
                        "job_id": job_id,
                        "jobId": job_id,
                        "continuation_token": cont,
                        "continuationToken": cont,
                        "user_intent": f"Check design generation status for job {job_id}"[:250],
                    },
                )
                res = await self.client.call_tool(str(async_tool["name"]), poll_args)
        if isinstance(res, dict) and isinstance(res.get("data"), dict):
            payload = res["data"]
            single_design = payload.get("design") if isinstance(payload.get("design"), dict) else None
            designs = payload.get("designs") or payload.get("candidates") or payload.get("items")
            if designs is None and single_design is not None:
                designs = [single_design]
            out = dict(res)
            if "status" in payload:
                out["status"] = payload["status"]
            if designs is not None:
                out["designs"] = designs
            first = single_design or (designs[0] if isinstance(designs, list) and designs and isinstance(designs[0], dict) else None)
            if isinstance(first, dict):
                did = first.get("id") or first.get("design_id")
                url = first.get("url") or first.get("edit_url")
                if did:
                    out["design_id"] = did
                if url:
                    out["edit_url"] = url
            return out
        return res

    async def _export_design(self, params: ExportDesignInput) -> Dict[str, Any]:
        tools = await self.client.list_tools()
        tool_obj = self._match_tool_name(tools, ("export-design", "create-export"))
        if not tool_obj:
            raise RuntimeError(
                f"No export-design tool found on Canva MCP. Available: {[t.get('name') for t in tools]}"
            )

        target_id = params.design_id.strip()
        if not re.match(r"^D[A-Za-z0-9_-]{10}$", target_id):
            found = await self._search_designs(SearchDesignsInput(query=target_id, limit=1))
            designs = found.get("designs") if isinstance(found, dict) else None
            if isinstance(designs, list) and designs and isinstance(designs[0], dict):
                resolved = str(designs[0].get("design_id") or designs[0].get("id") or "").strip()
                if resolved:
                    target_id = resolved

        schema_props = (tool_obj.get("inputSchema") or {}).get("properties") or {}
        format_schema = schema_props.get("format") or {}
        format_val: Any = {"type": params.format} if format_schema.get("type") == "object" else params.format
        args = self._build_args_from_schema(
            tool_obj,
            {
                "design_id": target_id,
                "designId": target_id,
                "format": format_val,
                "export_format": params.format,
                "user_intent": f"Export design {target_id} as {params.format}"[:250],
            },
        )
        return await self.client.call_tool(str(tool_obj["name"]), args)

    async def _call_tool(self, params: CallCanvaToolInput) -> Dict[str, Any]:
        args = dict(params.arguments or {})
        tools = await self.client.list_tools()
        tool_obj = self._match_tool_name(tools, (params.tool_name,))
        if tool_obj:
            props = ((tool_obj.get("inputSchema") or {}).get("properties") or {})
            if "user_intent" in props and not args.get("user_intent"):
                args["user_intent"] = f"Execute Canva MCP tool {params.tool_name}"[:250]
            return await self.client.call_tool(str(tool_obj["name"]), args)
        return await self.client.call_tool(params.tool_name, args)
