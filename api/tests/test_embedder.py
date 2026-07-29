import math

import httpx

from app.config import settings
from app.library.embedder import FakeEmbedder, VoyageEmbedder, get_embedder


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def test_fake_is_deterministic_and_normalized():
    e = FakeEmbedder()
    v1, v2 = e.embed(["multi agent orchestration"] * 2)
    assert v1 == v2
    assert len(v1) == settings.embed_dim
    assert math.isclose(sum(x * x for x in v1), 1.0, rel_tol=1e-6)


def test_fake_overlap_beats_disjoint():
    e = FakeEmbedder()
    q, near, far = e.embed(
        ["agent orchestration router", "multi agent orchestration project", "chemistry solubility lab"]
    )
    assert cosine(q, near) > cosine(q, far)


def test_voyage_request_shape():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        captured.update(json.loads(request.content))
        return httpx.Response(
            200, json={"data": [{"index": 0, "embedding": [0.5] * settings.embed_dim}]}
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = VoyageEmbedder(client=client).embed(["hello"])
    assert captured["model"] == settings.embedding_model
    assert captured["input"] == ["hello"]
    assert len(out[0]) == settings.embed_dim


def test_get_embedder_defaults_to_fake_without_key():
    assert isinstance(get_embedder(), FakeEmbedder)
