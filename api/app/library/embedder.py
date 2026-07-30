import hashlib
import math
import re
import time
from collections.abc import Callable, Iterator
from functools import lru_cache
from typing import Protocol

import httpx

from app.config import settings


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeEmbedder:
    """Deterministic bag-of-words embedding: each word hashes to a dimension. Word overlap produces cosine similarity, so retrieval logic is testable offline."""

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or settings.embed_dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._one(t) for t in texts]

    def _one(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            idx = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]


class VoyageEmbedder:
    """Voyage AI embeddings. Model name comes from EMBEDDING_MODEL; verify it against docs.voyageai.com on first real use.

    Batches are capped by estimated tokens as well as item count, because Voyage rate limits on tokens per
    minute and an account with no payment method on file gets a small allowance. 429 is throttling rather
    than failure, so it is retried with backoff instead of surfacing as an error.
    """

    URL = "https://api.voyageai.com/v1/embeddings"
    MAX_BATCH_ITEMS = 128
    MAX_BATCH_TOKENS = 8000
    MAX_ATTEMPTS = 6
    BACKOFF_BASE_SECONDS = 5.0
    BACKOFF_CAP_SECONDS = 60.0

    def __init__(
        self,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.client = client or httpx.Client(timeout=60)
        self.sleep = sleep

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for batch in self._batches(texts):
            out.extend(self._embed_batch(batch))
        return out

    def _batches(self, texts: list[str]) -> Iterator[list[str]]:
        """Group texts so no request exceeds the item or token budget. A single oversized text goes alone."""
        batch: list[str] = []
        tokens = 0
        for text in texts:
            estimate = self._estimate_tokens(text)
            over_budget = len(batch) >= self.MAX_BATCH_ITEMS or tokens + estimate > self.MAX_BATCH_TOKENS
            if batch and over_budget:
                yield batch
                batch, tokens = [], 0
            batch.append(text)
            tokens += estimate
        if batch:
            yield batch

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        """Chars-per-token heuristic. Only needs to be close enough to keep requests under the limit."""
        return max(1, len(text) // 4)

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        for attempt in range(self.MAX_ATTEMPTS):
            resp = self.client.post(
                self.URL,
                headers={"Authorization": f"Bearer {settings.voyage_api_key}"},
                json={"model": settings.embedding_model, "input": texts},
            )
            if resp.status_code == 429 and attempt < self.MAX_ATTEMPTS - 1:
                self.sleep(self._backoff_seconds(resp, attempt))
                continue
            resp.raise_for_status()
            data = sorted(resp.json()["data"], key=lambda d: d["index"])
            return [d["embedding"] for d in data]
        raise AssertionError("unreachable: loop either returns or raises")

    def _backoff_seconds(self, resp: httpx.Response, attempt: int) -> float:
        retry_after = resp.headers.get("Retry-After")
        if retry_after:
            try:
                return min(float(retry_after), self.BACKOFF_CAP_SECONDS)
            except ValueError:
                pass
        return min(self.BACKOFF_BASE_SECONDS * (2**attempt), self.BACKOFF_CAP_SECONDS)


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    if settings.fake_embeddings or not settings.voyage_api_key:
        return FakeEmbedder()
    return VoyageEmbedder()
