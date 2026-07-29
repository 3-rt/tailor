from pathlib import Path

import httpx

from app.pipeline.llm import LLMError
from app.pipeline.nodes.ingest import fetch_url, ingest_node
from app.pipeline.state import JobState, ParsedJD, Question

FIXTURES = Path(__file__).parent / "fixtures"


def _state(**kw) -> JobState:
    defaults = {"job_id": "j1", "source_kind": "text", "source_value": "raw jd text"}
    return JobState(**{**defaults, **kw})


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
    state, usage = ingest_node(_state(source_value=jd), llm_client=object())

    assert state.parsed.company == "Acme Robotics"
    assert state.parsed.questions[0].word_limit == 200
    assert usage.input_tokens == 50
    assert jd in stub.prompts[0], "the JD text must reach the prompt verbatim"


def test_ingest_handles_a_posting_with_no_questions(monkeypatch):
    """No-questions postings are first-class; the draft stage will no-op (spec section 2.4)."""
    parsed = ParsedJD(company="Beta Corp", role="Platform Engineer", requirements=["Kubernetes"], questions=[])
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", StubLLM(parsed))

    jd = (FIXTURES / "jd_no_questions.txt").read_text()
    state, _ = ingest_node(_state(source_value=jd), llm_client=object())

    assert state.parsed.questions == []
    assert state.failed_node is None


def test_ingest_fetches_a_url_before_parsing(monkeypatch):
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html><body><h1>Engineer at Acme</h1></body></html>")

    http = httpx.Client(transport=httpx.MockTransport(handler))
    state = _state(source_kind="url", source_value="https://boards.example/jobs/1")
    ingest_node(state, llm_client=object(), http_client=http)

    assert "Engineer at Acme" in stub.prompts[0]


def test_ingest_falls_back_to_raw_text_when_the_url_is_blocked(monkeypatch):
    """Many boards block scrapers, so a failed fetch must not fail the run (spec section 5)."""
    parsed = ParsedJD(company="Acme", role="Engineer", requirements=[], questions=[])
    stub = StubLLM(parsed)
    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", stub)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    state = _state(source_kind="url", source_value="https://boards.example/jobs/1")
    state, _ = ingest_node(state, llm_client=object(), http_client=http)

    assert state.parsed.company == "Acme"
    assert "https://boards.example/jobs/1" in stub.prompts[0]


def test_ingest_records_the_failure_on_state(monkeypatch):
    def boom(*a, **kw):
        raise LLMError("model unavailable")

    monkeypatch.setattr("app.pipeline.nodes.ingest.extract", boom)
    state, usage = ingest_node(_state(), llm_client=object())

    assert state.failed_node == "ingest"
    assert "model unavailable" in state.error
    assert state.parsed is None
    assert usage.input_tokens == 0


def test_fetch_url_strips_html_to_text():
    def handler(request: httpx.Request) -> httpx.Response:
        html = "<html><head><style>p{color:red}</style></head><body><p>Hello</p><script>x=1</script></body></html>"
        return httpx.Response(200, text=html)

    text = fetch_url("https://example.com", client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert "Hello" in text
    assert "color:red" not in text and "x=1" not in text
