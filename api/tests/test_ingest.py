import socket
from pathlib import Path

import httpx
import pytest

from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.llm import LLMError, _with_usage
from app.pipeline.nodes.ingest import (
    MAX_BODY_BYTES,
    MAX_REDIRECTS,
    MIN_BODY_CHARS,
    BlockedURL,
    fetch_url,
    ingest_node,
)
from app.pipeline.state import JobState, ParsedJD, Question

FIXTURES = Path(__file__).parent / "fixtures"

PUBLIC_IP = "93.184.216.34"

# A page of prose, like a real posting: short enough to read, long enough to clear MIN_BODY_CHARS,
# which fetch_url uses to tell a posting from an unrendered shell.
POSTING_HTML = (
    "<html><body><h1>Engineer at Acme</h1><p>"
    + "We are hiring a backend engineer to build and operate our services. " * 5
    + "</p></body></html>"
)


def _state(**kw) -> JobState:
    defaults = {"job_id": "j1", "source_kind": "text", "source_value": "raw jd text"}
    return JobState(**{**defaults, **kw})


def _resolves_to(monkeypatch, mapping: dict[str, str] | str) -> None:
    """Stub DNS so the public-address guard never makes a real network call."""
    if isinstance(mapping, str):
        monkeypatch.setattr("app.pipeline.nodes.ingest._resolve", lambda host, port: [mapping])
        return
    monkeypatch.setattr(
        "app.pipeline.nodes.ingest._resolve", lambda host, port: [mapping.get(host, PUBLIC_IP)]
    )


class StubLLM:
    """Stands in for app.pipeline.llm.extract. Records the prompt it was handed."""

    def __init__(self, parsed):
        self.parsed = parsed
        self.prompts: list[str] = []

    def __call__(self, client, prompt, schema, **kw):
        self.prompts.append(prompt)
        from app.pipeline.events import Usage

        return self.parsed, Usage(
            input_tokens=50, output_tokens=10, cache_read_tokens=0, cache_write_tokens=0, web_searches=0
        )


def test_ingest_parses_text_into_state(monkeypatch):
    parsed = ParsedJD(
        company="Acme Robotics",
        role="Senior Backend Engineer",
        location="Remote, US",
        requirements=["3+ years backend", "Python and SQL"],
        questions=[Question(text="Why Acme?", word_limit=200)],
    )
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)

    jd = (FIXTURES / "jd_with_questions.txt").read_text()
    state, usage = ingest_node(_state(source_value=jd), deps=NodeDeps(llm=object()))

    assert state.parsed.company == "Acme Robotics"
    assert state.parsed.questions[0].word_limit == 200
    assert usage.input_tokens == 50
    assert jd in stub.prompts[0], "the JD text must reach the prompt verbatim"


def test_ingest_handles_a_posting_with_no_questions(monkeypatch):
    """No-questions postings are first-class; the draft stage will no-op (spec section 2.4)."""
    parsed = ParsedJD(company="Beta Corp", role="Platform Engineer", requirements=["Kubernetes"], questions=[])
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", StubLLM(parsed))

    jd = (FIXTURES / "jd_no_questions.txt").read_text()
    state, _ = ingest_node(_state(source_value=jd), deps=NodeDeps(llm=object()))

    assert state.parsed.questions == []
    assert state.failed_node is None


def test_ingest_fetches_a_url_before_parsing(monkeypatch):
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=POSTING_HTML)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    state = _state(source_kind="url", source_value="https://boards.example/jobs/1")
    ingest_node(state, deps=NodeDeps(llm=object()), http_client=http)

    assert "Engineer at Acme" in stub.prompts[0]


def test_ingest_falls_back_to_raw_text_when_the_url_is_blocked(monkeypatch):
    """Many boards block scrapers, so a failed fetch must not fail the run (spec section 5)."""
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    state = _state(source_kind="url", source_value="https://boards.example/jobs/1")
    state, _ = ingest_node(state, deps=NodeDeps(llm=object()), http_client=http)

    assert state.parsed.company == "Acme"
    assert "https://boards.example/jobs/1" in stub.prompts[0]


def test_ingest_records_the_failure_on_state(monkeypatch):
    def boom(*a, **kw):
        raise LLMError("model unavailable")

    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", boom)
    state, usage = ingest_node(_state(), deps=NodeDeps(llm=object()))

    assert state.failed_node == "ingest"
    assert "model unavailable" in state.error
    assert state.parsed is None
    assert usage.input_tokens == 0


def test_ingest_records_a_non_llm_failure_on_state(monkeypatch):
    """An SDK rate limit is not an LLMError, and this node promises that nothing escapes it."""

    def boom(*a, **kw):
        raise RuntimeError("429 rate limited")

    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", boom)
    state, usage = ingest_node(_state(), deps=NodeDeps(llm=object()))

    assert state.failed_node == "ingest"
    assert "429 rate limited" in state.error
    assert state.parsed is None
    assert usage.input_tokens == 0


def test_ingest_preserves_usage_when_extraction_fails(monkeypatch):
    billed = Usage(input_tokens=12, output_tokens=3, cache_read_tokens=0, cache_write_tokens=0, web_searches=0)

    def boom(*args, **kwargs):
        raise _with_usage(LLMError("model refused"), billed)

    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", boom)
    state, usage = ingest_node(_state(), deps=NodeDeps(llm=object()))

    assert state.failed_node == "ingest"
    assert usage == billed


def test_fetch_url_strips_html_to_text(monkeypatch):
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        html = (
            "<html><head><style>p{color:red}</style></head><body>"
            + POSTING_HTML
            + "<script>x=1</script></body></html>"
        )
        return httpx.Response(200, text=html)

    text = fetch_url("https://example.com", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert "Engineer at Acme" in text
    assert "color:red" not in text and "x=1" not in text


def test_fetch_url_connects_to_the_validated_address(monkeypatch):
    _resolves_to(monkeypatch, PUBLIC_IP)
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["request"] = request
        return httpx.Response(200, text=POSTING_HTML)

    fetch_url("https://boards.example/jobs/1", client=httpx.Client(transport=httpx.MockTransport(handler)))

    request = seen["request"]
    assert request.url.host == PUBLIC_IP
    assert request.headers["host"] == "boards.example"
    assert request.extensions["sni_hostname"] == b"boards.example"


def test_fetch_url_follows_a_redirect_to_another_public_host(monkeypatch):
    """Boards redirect constantly, so the guard must not break an ordinary hop."""
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/jobs/1":
            return httpx.Response(302, headers={"Location": "https://careers.example/postings/1"})
        return httpx.Response(200, text=POSTING_HTML)

    text = fetch_url(
        "https://boards.example/jobs/1", client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    assert "Engineer at Acme" in text


def test_fetch_url_refuses_a_non_http_scheme():
    with pytest.raises(BlockedURL):
        fetch_url("file:///etc/passwd")


def test_fetch_url_treats_a_malformed_url_as_blocked():
    """urlsplit raises a bare ValueError on a broken authority, which would otherwise escape the node.

    POST /jobs classifies any http:// string as a url, so a typo like this arrives from real input.
    """
    for url in ("http://[::1", "http://example.com:notaport/jobs/1"):
        with pytest.raises(BlockedURL):
            fetch_url(url)


def test_fetch_url_treats_an_unresolvable_host_as_blocked(monkeypatch):
    def unresolvable(host, port, **kw):
        raise socket.gaierror("Name or service not known")

    monkeypatch.setattr("app.pipeline.nodes.ingest.socket.getaddrinfo", unresolvable)
    with pytest.raises(BlockedURL):
        fetch_url("http://no-such-host.example/jobs/1")


def test_fetch_url_treats_an_invalid_idna_host_as_blocked(monkeypatch):
    """getaddrinfo raises UnicodeError, not gaierror, for a label that cannot be IDNA-encoded."""

    def bad_label(host, port, **kw):
        raise UnicodeError("label too long")

    monkeypatch.setattr("app.pipeline.nodes.ingest.socket.getaddrinfo", bad_label)
    with pytest.raises(BlockedURL):
        fetch_url("http://" + "a" * 300 + ".example/jobs/1")


def test_ingest_falls_back_to_raw_text_when_the_url_is_malformed(monkeypatch):
    """The whole point of normalizing these errors: a bad url degrades to paste, it does not fail the run."""
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)

    state = _state(source_kind="url", source_value="http://[::1")
    state, _ = ingest_node(state, deps=NodeDeps(llm=object()))

    assert state.failed_node is None, "a malformed url must not fail the run"
    assert state.parsed.company == "Acme"
    assert "http://[::1" in stub.prompts[0]


def test_fetch_url_refuses_a_host_on_the_private_network(monkeypatch):
    """The worker sits next to postgres, redis, and a metadata endpoint; none of them are postings."""
    _resolves_to(monkeypatch, "169.254.169.254")

    with pytest.raises(BlockedURL):
        fetch_url("http://metadata.example/latest/meta-data/")


def test_fetch_url_checks_every_redirect_hop(monkeypatch):
    """A public host can still redirect inward, so the destination is re-checked on each hop."""
    _resolves_to(monkeypatch, {"internal.example": "127.0.0.1"})

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://internal.example/secrets"})

    with pytest.raises(BlockedURL):
        fetch_url(
            "https://boards.example/jobs/1", client=httpx.Client(transport=httpx.MockTransport(handler))
        )


def test_fetch_url_caps_redirect_hops(monkeypatch):
    _resolves_to(monkeypatch, PUBLIC_IP)
    hops = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        hops["n"] += 1
        return httpx.Response(302, headers={"Location": f"https://boards.example/jobs/{hops['n']}"})

    with pytest.raises(BlockedURL):
        fetch_url(
            "https://boards.example/jobs/0", client=httpx.Client(transport=httpx.MockTransport(handler))
        )
    assert hops["n"] == MAX_REDIRECTS + 1


def test_fetch_url_refuses_a_body_over_the_ceiling(monkeypatch):
    """A timeout bounds time, not bytes, so an oversized page would otherwise land whole in the prompt."""
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="x" * (MAX_BODY_BYTES + 1))

    with pytest.raises(BlockedURL):
        fetch_url(
            "https://boards.example/jobs/1", client=httpx.Client(transport=httpx.MockTransport(handler))
        )


def test_fetch_url_refuses_an_oversized_body_with_no_content_length(monkeypatch):
    """A chunked response declares no length, so the ceiling has to hold while streaming as well."""
    _resolves_to(monkeypatch, PUBLIC_IP)
    sent = {"bytes": 0}

    def chunks():
        while sent["bytes"] <= MAX_BODY_BYTES:
            sent["bytes"] += 65536
            yield b"x" * 65536

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=chunks(), headers={"content-type": "text/html"})

    with pytest.raises(BlockedURL):
        fetch_url(
            "https://boards.example/jobs/1", client=httpx.Client(transport=httpx.MockTransport(handler))
        )


def test_fetch_url_treats_a_js_shell_page_as_blocked(monkeypatch):
    """A JS-rendered board fetches fine and strips to nothing, which is not a posting the model can read."""
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        html = '<html><body><div id="root"></div><script>window.__boot()</script></body></html>'
        return httpx.Response(200, text=html)

    with pytest.raises(BlockedURL):
        fetch_url(
            "https://boards.example/jobs/1", client=httpx.Client(transport=httpx.MockTransport(handler))
        )


def test_fetch_url_refuses_a_page_too_short_to_be_a_posting(monkeypatch):
    """An interstitial is not empty, just far too thin, so the floor is a length and not a blank check."""
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<p>You need to enable JavaScript to run this app.</p>")

    with pytest.raises(BlockedURL):
        fetch_url(
            "https://boards.example/jobs/1", client=httpx.Client(transport=httpx.MockTransport(handler))
        )
    assert MIN_BODY_CHARS > len("You need to enable JavaScript to run this app.")


def test_ingest_falls_back_to_raw_text_when_the_page_has_no_readable_body(monkeypatch):
    """An empty prompt would make the model invent a company, which save_checkpoint would then promote."""
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text='<html><body><div id="root"></div><script>x=1</script></body></html>')

    http = httpx.Client(transport=httpx.MockTransport(handler))
    state = _state(source_kind="url", source_value="https://boards.example/acme/backend-engineer")
    state, _ = ingest_node(state, deps=NodeDeps(llm=object()), http_client=http)

    assert state.failed_node is None, "an unrendered page must not fail the run"
    assert "https://boards.example/acme/backend-engineer" in stub.prompts[0], "the url slug is the fallback"


def test_fetch_url_refuses_a_non_text_body(monkeypatch):
    """A posting url that actually serves a pdf would otherwise be pasted into the prompt as binary."""
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"%PDF-1.7 \x00\x01binary", headers={"content-type": "application/pdf"})

    with pytest.raises(BlockedURL):
        fetch_url(
            "https://boards.example/jobs/1.pdf", client=httpx.Client(transport=httpx.MockTransport(handler))
        )


def test_ingest_falls_back_to_raw_text_when_the_body_is_refused(monkeypatch):
    """The size and content-type guards must degrade to paste like every other blocked fetch."""
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)
    _resolves_to(monkeypatch, PUBLIC_IP)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"%PDF-1.7 binary", headers={"content-type": "application/pdf"})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    state = _state(source_kind="url", source_value="https://boards.example/jobs/1.pdf")
    state, _ = ingest_node(state, deps=NodeDeps(llm=object()), http_client=http)

    assert state.failed_node is None
    assert "https://boards.example/jobs/1.pdf" in stub.prompts[0]
    assert "%PDF" not in stub.prompts[0], "the refused body must not reach the prompt"


def test_ingest_falls_back_to_raw_text_when_the_url_is_not_public(monkeypatch):
    """A blocked fetch is not a run failure, whatever blocked it."""
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)
    _resolves_to(monkeypatch, "127.0.0.1")

    state = _state(source_kind="url", source_value="http://api:8000/jobs")
    state, _ = ingest_node(state, deps=NodeDeps(llm=object()))

    assert state.failed_node is None
    assert "http://api:8000/jobs" in stub.prompts[0]
