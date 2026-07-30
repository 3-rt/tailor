import math

import httpx
import pytest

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


def _mock_voyage(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _ok(texts: list[str]) -> httpx.Response:
    return httpx.Response(
        200,
        json={"data": [{"index": i, "embedding": [0.5] * settings.embed_dim} for i in range(len(texts))]},
    )


def test_voyage_splits_batches_over_token_budget():
    """A batch big enough to blow the per-minute token limit is split, and order survives."""
    import json

    requests: list[list[str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        requests.append(texts)
        return _ok(texts)

    # Each text estimates to ~2500 tokens, so a 8000-token budget fits three per request.
    texts = ["word " * 2000 for _ in range(7)]
    out = VoyageEmbedder(client=_mock_voyage(handler)).embed(texts)

    assert len(requests) > 1
    assert [t for batch in requests for t in batch] == texts
    assert all(sum(len(t) // 4 for t in batch) <= VoyageEmbedder.MAX_BATCH_TOKENS for batch in requests)
    assert len(out) == len(texts)


def test_voyage_sends_oversized_text_alone():
    """A single text larger than the budget cannot be split, so it gets its own request."""
    import json

    requests: list[list[str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        requests.append(texts)
        return _ok(texts)

    huge = "x " * (VoyageEmbedder.MAX_BATCH_TOKENS * 4)
    VoyageEmbedder(client=_mock_voyage(handler)).embed(["small", huge, "also small"])

    assert [huge] in requests


def test_voyage_retries_on_rate_limit():
    """429 is the free tier throttling us, not a failure: back off and retry."""
    slept: list[float] = []
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(429, json={"detail": "rate limit"})
        return _ok(["hello"])

    out = VoyageEmbedder(client=_mock_voyage(handler), sleep=slept.append).embed(["hello"])

    assert calls["n"] == 3
    assert len(slept) == 2
    assert slept == sorted(slept), "backoff should not shrink between attempts"
    assert len(out[0]) == settings.embed_dim


def test_voyage_honours_retry_after_header():
    calls = {"n": 0}
    slept: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "12"}, json={})
        return _ok(["hello"])

    VoyageEmbedder(client=_mock_voyage(handler), sleep=slept.append).embed(["hello"])
    assert slept == [12.0]


def test_voyage_caps_an_oversized_retry_after_header():
    """A server asking for an hour would stall the import with no output; the cap still applies."""
    calls = {"n": 0}
    slept: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "3600"}, json={})
        return _ok(["hello"])

    VoyageEmbedder(client=_mock_voyage(handler), sleep=slept.append).embed(["hello"])
    assert slept == [VoyageEmbedder.BACKOFF_CAP_SECONDS]


def test_voyage_gives_up_after_max_retries():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={})

    with pytest.raises(httpx.HTTPStatusError):
        VoyageEmbedder(client=_mock_voyage(handler), sleep=lambda _: None).embed(["hello"])
