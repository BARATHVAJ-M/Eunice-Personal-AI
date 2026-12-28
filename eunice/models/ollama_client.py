"""Custom Async Client for Local Ollama Inference & Streaming."""
from contextlib import asynccontextmanager
import inspect
import json
import time
from typing import Any, AsyncGenerator, Callable, Dict, List, Optional, Union
import httpx

from eunice.core.exceptions import OllamaOfflineError
from eunice.foundation.config import settings
from eunice.foundation.utils.logger import logger

_REAL_ASYNC_CLIENT = httpx.AsyncClient


class OllamaConnectionError(OllamaOfflineError):
    """Raised when the local Ollama daemon is unreachable or returns an HTTP error."""


class OllamaClient:
    """Handles pooled async HTTP communication with local Ollama daemon."""

    def __init__(self, base_url: Optional[str] = None):
        self._explicit_base_url = base_url
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def base_url(self) -> str:
        return (self._explicit_base_url or settings.secrets.ollama_base_url).rstrip("/")

    @asynccontextmanager
    async def _acquire_client(self, timeout: Union[float, httpx.Timeout]):
        """Reuses a persistent pooled AsyncClient in production; honors test patches."""
        if httpx.AsyncClient is not _REAL_ASYNC_CLIENT:
            async with httpx.AsyncClient(timeout=timeout) as mocked_client:
                yield mocked_client
            return
        if self._client is None or self._client.is_closed:
            self._client = _REAL_ASYNC_CLIENT(
                limits=httpx.Limits(max_keepalive_connections=4, max_connections=10)
            )
        yield self._client

    async def aclose(self) -> None:
        """Closes the persistent HTTP connection pool cleanly on shutdown."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    async def is_healthy(self) -> bool:
        try:
            async with self._acquire_client(3.0) as client:
                res = await client.get(f"{self.base_url}/api/tags", timeout=3.0)
                return res.status_code == 200
        except Exception:
            return False

    async def list_models(self) -> List[str]:
        try:
            async with self._acquire_client(5.0) as client:
                res = await client.get(f"{self.base_url}/api/tags", timeout=5.0)
                if res.status_code == 200:
                    return [m["name"] for m in res.json().get("models", []) if m.get("name")]
        except Exception as e:
            logger.warning(f"Failed to list Ollama models: {e}")
        return []

    async def list_chat_models(self) -> List[str]:
        """Lists installed Ollama models usable for chat/reasoning (excludes pure embed models)."""
        installed = await self.list_models()
        embed_name = settings.models.embedding_model
        chat_models = [m for m in installed if m != embed_name and "embed" not in m.lower()]
        return chat_models or installed

    async def resolve_chat_model(self, requested_model: Optional[str] = None) -> str:
        """Selects requested model, configured default_model (qwen3.5:4b), or first installed chat model."""
        if requested_model and requested_model.strip():
            return requested_model.strip()

        configured = settings.models.default_model
        chat_models = await self.list_chat_models()
        if not chat_models or configured in chat_models:
            return configured
        return chat_models[0]

    def _build_payload(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str],
        stream: bool,
        think_and_flush: Optional[bool] = None,
        json_mode: bool = False,
        response_schema: Optional[Dict[str, Any]] = None,
        thinking: Optional[bool] = None,
        context_window: Optional[int] = None,
        keep_alive: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        flush = settings.models.think_and_flush if think_and_flush is None else think_and_flush
        use_thinking = settings.models.chat_thinking if thinking is None else thinking
        effective_keep_alive = (
            "0s"
            if flush
            else (keep_alive if keep_alive else settings.models.keep_alive)
        )
        effective_ctx = (
            int(context_window)
            if context_window is not None
            else settings.models.context_window
        )
        options: Dict[str, Any] = {"num_ctx": effective_ctx}
        if max_tokens is not None:
            options["num_predict"] = int(max_tokens)
        payload: Dict[str, Any] = {
            "model": model or settings.models.default_model,
            "messages": messages,
            "stream": stream,
            "think": bool(use_thinking),
            "keep_alive": effective_keep_alive,
            "options": options,
        }
        if response_schema is not None:
            payload["format"] = response_schema
        elif json_mode:
            payload["format"] = "json"
        return payload

    @staticmethod
    def _maybe_relax_http_400_payload(payload: Dict[str, Any], body: bytes) -> Optional[Dict[str, Any]]:
        """Relaxes unsupported 'think', structured schema, or undersized 'num_ctx' on Ollama HTTP 400."""
        lowered = body.lower()
        if b"think" in lowered and "think" in payload:
            next_payload = dict(payload)
            next_payload.pop("think", None)
            return next_payload
        if b"context length" in lowered or b"longer than" in lowered:
            opts = dict(payload.get("options") or {})
            cur_ctx = int(opts.get("num_ctx") or settings.models.context_window or 4096)
            if cur_ctx < 16384:
                opts["num_ctx"] = min(max(cur_ctx * 2, 8192), 16384)
                next_payload = dict(payload)
                next_payload["options"] = opts
                return next_payload
        if isinstance(payload.get("format"), dict):
            next_payload = dict(payload)
            next_payload["format"] = "json"
            return next_payload
        return None

    async def chat_stream_events(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        think_and_flush: Optional[bool] = None,
        thinking: Optional[bool] = None,
        context_window: Optional[int] = None,
        keep_alive: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> AsyncGenerator[Dict[str, str], None]:
        """Streams structured dicts: {'type': 'thinking'|'content', 'content': str}."""
        payload = self._build_payload(
            messages,
            model,
            stream=True,
            think_and_flush=think_and_flush,
            thinking=thinking,
            context_window=context_window,
            keep_alive=keep_alive,
            max_tokens=max_tokens,
        )
        timeout = httpx.Timeout(float(settings.models.request_timeout_seconds), connect=10.0)

        try:
            async with self._acquire_client(timeout) as client:
                req_kwargs: Dict[str, Any] = {"timeout": timeout} if client is self._client else {}
                for attempt in (0, 1, 2):
                    async with client.stream("POST", f"{self.base_url}/api/chat", json=payload, **req_kwargs) as response:
                        if response.status_code == 400 and attempt < 2:
                            body = await response.aread()
                            relaxed = self._maybe_relax_http_400_payload(payload, body)
                            if relaxed is not None:
                                payload = relaxed
                                continue
                            detail = body.decode("utf-8", errors="ignore")[:240]
                            raise OllamaConnectionError(f"Ollama returned HTTP 400: {detail}")
                        if response.status_code != 200:
                            body = await response.aread()
                            detail = body.decode("utf-8", errors="ignore")[:240]
                            raise OllamaConnectionError(
                                f"Ollama returned HTTP {response.status_code}: {detail or 'request rejected'}"
                            )

                        async for line in response.aiter_lines():
                            if not line:
                                continue
                            try:
                                chunk = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            if chunk.get("error"):
                                raise OllamaConnectionError(str(chunk["error"]))
                            msg = chunk.get("message") or {}
                            thinking_part = msg.get("thinking") or ""
                            if thinking_part:
                                yield {"type": "thinking", "content": thinking_part}
                            content = msg.get("content", "")
                            if content:
                                yield {"type": "content", "content": content}
                        break
        except OllamaConnectionError:
            raise
        except Exception as exc:
            raise OllamaConnectionError(
                f"Failed to reach Ollama at {self.base_url}: {exc}"
            ) from exc

    async def chat_stream(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        think_and_flush: Optional[bool] = None,
        thinking: Optional[bool] = None,
        context_window: Optional[int] = None,
        keep_alive: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> AsyncGenerator[str, None]:
        async for ev in self.chat_stream_events(
            messages=messages,
            model=model,
            think_and_flush=think_and_flush,
            thinking=thinking,
            context_window=context_window,
            keep_alive=keep_alive,
            max_tokens=max_tokens,
        ):
            if ev.get("type") == "content" and ev.get("content"):
                yield ev["content"]

    async def generate_json(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        think_and_flush: Optional[bool] = None,
        thinking: Optional[bool] = None,
        context_window: Optional[int] = None,
        keep_alive: Optional[str] = None,
        max_tokens: Optional[int] = None,
        on_progress: Optional[Callable[[int, float], Any]] = None,
        response_schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Streaming structured JSON call for reliable task planning with live token progress."""
        effective_thinking = (
            getattr(settings.models, "task_planning_thinking", False)
            if thinking is None
            else thinking
        )
        effective_ctx = (
            getattr(settings.models, "planning_context_window", settings.models.context_window)
            if context_window is None
            else context_window
        )
        effective_max_tokens = (
            getattr(settings.models, "planning_max_tokens", None)
            if max_tokens is None
            else max_tokens
        )
        payload = self._build_payload(
            messages,
            model,
            stream=True,
            think_and_flush=think_and_flush,
            json_mode=True,
            response_schema=response_schema,
            thinking=effective_thinking,
            context_window=effective_ctx,
            keep_alive=keep_alive,
            max_tokens=effective_max_tokens,
        )

        timeout_sec = float(settings.models.request_timeout_seconds)
        timeout = httpx.Timeout(timeout_sec, connect=10.0)
        parts: List[str] = []
        started = time.monotonic()
        last_notify = started
        token_chunks = 0

        try:
            async with self._acquire_client(timeout) as client:
                req_kwargs: Dict[str, Any] = {"timeout": timeout} if client is self._client else {}
                for attempt in (0, 1, 2):
                    async with client.stream("POST", f"{self.base_url}/api/chat", json=payload, **req_kwargs) as response:
                        if response.status_code == 400 and attempt < 2:
                            body = await response.aread()
                            relaxed = self._maybe_relax_http_400_payload(payload, body)
                            if relaxed is not None:
                                payload = relaxed
                                continue
                            detail = body.decode("utf-8", errors="ignore")[:240]
                            raise OllamaConnectionError(f"Ollama returned HTTP 400: {detail}")
                        if response.status_code != 200:
                            body = await response.aread()
                            detail = body.decode("utf-8", errors="ignore")[:240]
                            raise OllamaConnectionError(
                                f"Ollama returned HTTP {response.status_code}: {detail or 'request rejected'}"
                            )

                        async for line in response.aiter_lines():
                            if not line:
                                continue
                            try:
                                chunk = json.loads(line)
                            except json.JSONDecodeError:
                                continue
                            if chunk.get("error"):
                                raise OllamaConnectionError(str(chunk["error"]))

                            msg = chunk.get("message") or {}
                            content = msg.get("content", "")
                            thinking_tok = msg.get("thinking", "")
                            if content:
                                parts.append(content)
                                token_chunks += 1
                            elif thinking_tok:
                                token_chunks += 1

                            if on_progress is not None and token_chunks > 0:
                                now = time.monotonic()
                                if now - last_notify >= 1.5:
                                    last_notify = now
                                    res = on_progress(token_chunks, now - started)
                                    if inspect.isawaitable(res):
                                        await res
                        break
        except OllamaConnectionError:
            raise
        except httpx.TimeoutException as exc:
            raise OllamaConnectionError(
                f"Local model '{payload.get('model')}' timed out after {int(timeout_sec)}s while planning."
            ) from exc
        except Exception as exc:
            raise OllamaConnectionError(
                f"Failed to reach Ollama at {self.base_url}: {exc}"
            ) from exc

        raw_content = "".join(parts).strip() or "{}"
        if raw_content.startswith("```"):
            lines = raw_content.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            raw_content = "\n".join(lines).strip()
        return json.loads(raw_content)

    async def chat_once(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        think_and_flush: Optional[bool] = None,
        thinking: Optional[bool] = False,
        context_window: Optional[int] = None,
        keep_alive: Optional[str] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """Non-streaming plain-text completion for post-task summaries and helpers."""
        payload = self._build_payload(
            messages,
            model,
            stream=False,
            think_and_flush=think_and_flush,
            json_mode=False,
            thinking=thinking,
            context_window=context_window,
            keep_alive=keep_alive,
            max_tokens=max_tokens,
        )

        req_timeout = float(settings.models.request_timeout_seconds)
        try:
            async with self._acquire_client(req_timeout) as client:
                for attempt in (0, 1, 2):
                    response = await client.post(f"{self.base_url}/api/chat", json=payload, timeout=req_timeout)
                    if response.status_code == 400 and attempt < 2:
                        relaxed = self._maybe_relax_http_400_payload(payload, response.content)
                        if relaxed is not None:
                            payload = relaxed
                            continue
                    if response.status_code != 200:
                        detail = response.text[:240]
                        raise OllamaConnectionError(
                            f"Ollama returned HTTP {response.status_code}: {detail or 'request rejected'}"
                        )
                    break

                data = response.json()
                return str(data.get("message", {}).get("content", "")).strip()
        except OllamaConnectionError:
            raise
        except Exception as exc:
            raise OllamaConnectionError(
                f"Failed to reach Ollama at {self.base_url}: {exc}"
            ) from exc
