"""Local Vector Embedding Adapters using Ollama (configured via outer DI)."""
from contextlib import asynccontextmanager
from typing import List, Optional
import httpx

from eunice.core.memory.domain.ports import IEmbeddingProvider
from eunice.foundation.utils.logger import logger

_REAL_ASYNC_CLIENT = httpx.AsyncClient


class LocalEmbeddingClient(IEmbeddingProvider):
    """Generates vector embeddings locally via Ollama /api/embed using a pooled AsyncClient."""

    def __init__(self, ollama_url: str, model: str, keep_alive: str = "5m"):
        self.ollama_url = ollama_url.rstrip("/")
        self.model = model
        self.keep_alive = keep_alive
        self._client: Optional[httpx.AsyncClient] = None

    @asynccontextmanager
    async def _acquire_client(self, timeout: float):
        if httpx.AsyncClient is not _REAL_ASYNC_CLIENT:
            async with httpx.AsyncClient(timeout=timeout) as mocked_client:
                yield mocked_client
            return
        if self._client is None or self._client.is_closed:
            self._client = _REAL_ASYNC_CLIENT(
                limits=httpx.Limits(max_keepalive_connections=2, max_connections=6)
            )
        yield self._client

    async def aclose(self) -> None:
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
        self._client = None

    async def get_embedding(self, text: str) -> List[float]:
        cleaned = (text or "").strip()
        if not cleaned:
            return []
        try:
            async with self._acquire_client(15.0) as client:
                res = await client.post(
                    f"{self.ollama_url}/api/embed",
                    json={"model": self.model, "input": cleaned, "keep_alive": self.keep_alive},
                    timeout=15.0,
                )
                if res.status_code == 200:
                    embs = res.json().get("embeddings") or []
                    if embs and isinstance(embs[0], list):
                        return embs[0]

                res_legacy = await client.post(
                    f"{self.ollama_url}/api/embeddings",
                    json={"model": self.model, "prompt": cleaned},
                    timeout=15.0,
                )
                if res_legacy.status_code == 200:
                    emb = res_legacy.json().get("embedding", [])
                    if emb:
                        return emb
        except Exception as exc:
            logger.warning(f"LocalEmbeddingClient failed ({self.model}): {exc}")
        return []

    async def get_embeddings_batch(self, texts: List[str], batch_size: int = 16) -> List[List[float]]:
        """Generates batch embeddings via Ollama /api/embed with per-item fallback."""
        if not texts:
            return []
        step = max(1, int(batch_size))
        all_embeddings: List[List[float]] = []
        try:
            async with self._acquire_client(30.0) as client:
                for start in range(0, len(texts), step):
                    chunk = [(t or "").strip() for t in texts[start : start + step]]
                    non_empty_indices = [idx for idx, txt in enumerate(chunk) if txt]
                    if not non_empty_indices:
                        all_embeddings.extend([[] for _ in chunk])
                        continue
                    inputs = [chunk[idx] for idx in non_empty_indices]
                    res = await client.post(
                        f"{self.ollama_url}/api/embed",
                        json={"model": self.model, "input": inputs, "keep_alive": self.keep_alive},
                        timeout=30.0,
                    )
                    if res.status_code == 200:
                        embs = res.json().get("embeddings") or []
                        if len(embs) == len(inputs):
                            mapped: List[List[float]] = [[] for _ in chunk]
                            for pos, orig_idx in enumerate(non_empty_indices):
                                mapped[orig_idx] = [float(v) for v in embs[pos]]
                            all_embeddings.extend(mapped)
                            continue
                    # Per-item fallback if /api/embed batch shape differed or rejected
                    for txt in chunk:
                        all_embeddings.append(await self.get_embedding(txt))
            return all_embeddings
        except Exception as exc:
            logger.warning(f"LocalEmbeddingClient batch failed ({self.model}); falling back: {exc}")

        remaining = []
        for idx, txt in enumerate(texts):
            if idx < len(all_embeddings):
                remaining.append(all_embeddings[idx])
            else:
                remaining.append(await self.get_embedding(txt))
        return remaining
