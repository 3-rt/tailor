import pytest

from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.llm import LLMError, _with_usage
from app.pipeline.nodes.research import research_node
from app.pipeline.state import JobState, ParsedJD, ResearchBrief


def _usage(n: int = 1) -> Usage:
    return Usage(input_tokens=n, output_tokens=n, cache_read_tokens=0, cache_write_tokens=0, web_searches=n)


def _state() -> JobState:
    return JobState(
        job_id="j1",
        source_kind="text",
        source_value="jd",
        parsed=ParsedJD(company="Acme Robotics", role="Engineer", requirements=[], questions=[]),
    )


def test_research_node_builds_a_brief(monkeypatch):
    prompts = {}

    def fake_research(client, prompt, **kw):
        prompts["research"] = prompt
        return "Acme builds warehouse robots. Raised $50M Series B.", ["https://acme.example"], _usage(2)

    def fake_extract(client, prompt, schema, **kw):
        prompts["extract"] = prompt
        return ResearchBrief(summary="Acme builds warehouse robots.", funding="Series B", stack=["Python"]), _usage(1)

    monkeypatch.setattr("app.pipeline.nodes.research.research", fake_research)
    monkeypatch.setattr("app.pipeline.nodes.research.extract", fake_extract)

    state, usage = research_node(_state(), deps=NodeDeps(llm=object()))

    assert state.brief.summary == "Acme builds warehouse robots."
    assert state.brief.funding == "Series B"
    assert "Acme Robotics" in prompts["research"], "the company name must reach the search prompt"
    assert "warehouse robots" in prompts["extract"], "the brief is shaped from the search findings"
    assert usage.input_tokens == 3, "usage from both calls must be summed"
    assert usage.web_searches == 3


def test_research_node_keeps_search_urls_as_sources(monkeypatch):
    """The model shapes the brief but must not invent citations, so urls come from the search results."""

    def fake_research(client, prompt, **kw):
        return "findings", ["https://a.example", "https://b.example"], _usage()

    def fake_extract(client, prompt, schema, **kw):
        return ResearchBrief(summary="s", sources=["https://hallucinated.example"]), _usage()

    monkeypatch.setattr("app.pipeline.nodes.research.research", fake_research)
    monkeypatch.setattr("app.pipeline.nodes.research.extract", fake_extract)

    state, _ = research_node(_state(), deps=NodeDeps(llm=object()))
    assert state.brief.sources == ["https://a.example", "https://b.example"]


def test_research_node_rejects_findings_without_real_sources(monkeypatch):
    monkeypatch.setattr(
        "app.pipeline.nodes.research.research",
        lambda *args, **kwargs: ("unsupported findings", [], _usage(2)),
    )

    state, usage = research_node(_state(), deps=NodeDeps(llm=object()))

    assert state.failed_node == "research"
    assert state.brief is None
    assert "source" in state.error.lower()
    assert usage.input_tokens == 2


def test_research_node_requires_a_parsed_jd():
    with pytest.raises(ValueError):
        research_node(JobState(job_id="j1", source_kind="text", source_value="jd"), deps=NodeDeps(llm=object()))


def test_research_node_records_failure_on_state(monkeypatch):
    def boom(*a, **kw):
        raise LLMError("search unavailable")

    monkeypatch.setattr("app.pipeline.nodes.research.research", boom)
    state, usage = research_node(_state(), deps=NodeDeps(llm=object()))

    assert state.failed_node == "research"
    assert "search unavailable" in state.error
    assert state.brief is None
    assert usage.input_tokens == 0


def test_research_node_keeps_search_spend_when_the_brief_call_fails(monkeypatch):
    """The search already billed tokens and web_search requests; a later refusal must not erase them."""

    def fake_research(client, prompt, **kw):
        return "findings", ["https://a.example"], _usage(2)

    def boom(*a, **kw):
        raise LLMError("model declined the extraction request")

    monkeypatch.setattr("app.pipeline.nodes.research.research", fake_research)
    monkeypatch.setattr("app.pipeline.nodes.research.extract", boom)

    state, usage = research_node(_state(), deps=NodeDeps(llm=object()))

    assert state.failed_node == "research"
    assert state.brief is None
    assert usage.input_tokens == 2
    assert usage.web_searches == 2


def test_research_node_records_a_non_llm_failure_on_state(monkeypatch):
    """A rate limit or transport error from the SDK is not an LLMError, but the node still must not raise.

    The searches the first call made were billed, so their usage has to survive the failure too.
    """

    def fake_research(client, prompt, **kw):
        return "findings", ["https://a.example"], _usage(2)

    def boom(*a, **kw):
        raise RuntimeError("429 rate limited")

    monkeypatch.setattr("app.pipeline.nodes.research.research", fake_research)
    monkeypatch.setattr("app.pipeline.nodes.research.extract", boom)

    state, usage = research_node(_state(), deps=NodeDeps(llm=object()))

    assert state.failed_node == "research"
    assert "429 rate limited" in state.error
    assert state.brief is None
    assert usage.web_searches == 2, "billed web searches must survive a non-LLMError failure"


def test_research_node_recovers_spend_when_the_search_itself_raises(monkeypatch):
    """A failure inside research() never returns a usage tuple, so the spend rides on the error.

    Without this the most likely real failure - an SDK error partway through the search loop - reports
    zero tokens and zero web searches even though earlier turns were billed.
    """

    def boom(*a, **kw):
        raise _with_usage(RuntimeError("529 overloaded"), _usage(4))

    monkeypatch.setattr("app.pipeline.nodes.research.research", boom)
    state, usage = research_node(_state(), deps=NodeDeps(llm=object()))

    assert state.failed_node == "research"
    assert "529 overloaded" in state.error
    assert state.brief is None
    assert usage.input_tokens == 4
    assert usage.web_searches == 4
