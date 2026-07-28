import hashlib
import math
import re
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
    """Voyage AI embeddings. Model name comes from EMBEDDING_MODEL; verify it against docs.voyageai.com on first real use."""

    URL = "https://api.voyageai.com/v1/embeddings"
    BATCH = 128

    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(timeout=30)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for i in range(0, len(texts), self.BATCH):
            resp = self.client.post(
                self.URL,
                headers={"Authorization": f"Bearer {settings.voyage_api_key}"},
                json={"model": settings.embedding_model, "input": texts[i : i + self.BATCH]},
            )
            resp.raise_for_status()
            data = sorted(resp.json()["data"], key=lambda d: d["index"])
            out.extend(d["embedding"] for d in data)
        return out


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    if settings.fake_embeddings or not settings.voyage_api_key:
        return FakeEmbedder()
    return VoyageEmbedder()
