import uuid
from types import SimpleNamespace

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)
from pydantic import BaseModel

from app import tracing
from app.pipeline.llm import LLMRefusal, LLMTruncated, extract, research, usage_of


class Person(BaseModel):
    name: str
    age: int


def _usage(**kw):
    defaults = {"input_tokens": 10, "output_tokens": 5}
    return SimpleNamespace(**{**defaults, **kw})


class FakeMessages:
    def __init__(self, response, recorder=None):
        self._response = response
        self._recorder = recorder if recorder is not None else []

    def parse(self, **kwargs):
        self._recorder.append(kwargs)
        return self._response

    def create(self, **kwargs):
        self._recorder.append(kwargs)
        if isinstance(self._response, list):
            return self._response.pop(0)
        return self._response


class FakeClient:
    def __init__(self, response):
        self.calls = []
        self.messages = FakeMessages(response, self.calls)


@pytest.fixture()
def traced_spans():
    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key=f"pk-lf-llm-{uuid.uuid4()}",
        secret_key="sk-lf-test",
        span_exporter=exporter,
        tracing_enabled=True,
    )
    tracing.reset_tracing()
    tracing.configure_tracing(client=client)
    yield exporter
    client.shutdown()
    tracing.reset_tracing()


def test_extract_returns_parsed_model_and_usage():
    client = FakeClient(
        SimpleNamespace(
            stop_reason="end_turn",
            parsed_output=Person(name="Basil", age=22),
            usage=_usage(),
        )
    )
    person, usage = extract(client, "extract the person", Person)

    assert person.name == "Basil"
    assert usage.input_tokens == 10
    sent = client.calls[0]
    assert sent["model"] == "claude-opus-5"
    assert sent["output_format"] is Person
    assert "temperature" not in sent, "temperature returns 400 on claude-opus-5"
    assert "top_p" not in sent and "top_k" not in sent


def test_extract_accepts_a_model_override():
    client = FakeClient(
        SimpleNamespace(
            stop_reason="end_turn",
            parsed_output=Person(name="Basil", age=22),
            usage=_usage(),
        )
    )

    extract(client, "extract the person", Person, model="judge-model")

    assert client.calls[0]["model"] == "judge-model"


def test_extract_emits_a_generation_span(traced_spans):
    client = FakeClient(
        SimpleNamespace(
            stop_reason="end_turn",
            parsed_output=Person(name="Basil", age=22),
            usage=_usage(),
        )
    )

    extract(client, "extract the person", Person)
    tracing.flush_tracing()

    spans = traced_spans.get_finished_spans()
    assert [span.name for span in spans] == ["llm.extract"]
    assert spans[0].attributes["langfuse.observation.model.name"] == "claude-opus-5"


def test_extract_raises_on_refusal():
    """A refusal is HTTP 200 with empty content; reading it as success would crash later."""
    client = FakeClient(SimpleNamespace(stop_reason="refusal", parsed_output=None, usage=_usage()))
    with pytest.raises(LLMRefusal):
        extract(client, "extract the person", Person)


def test_research_collects_text_and_source_urls():
    resp = SimpleNamespace(
        stop_reason="end_turn",
        usage=_usage(server_tool_use=SimpleNamespace(web_search_requests=2)),
        content=[
            SimpleNamespace(
                type="web_search_tool_result",
                content=[
                    SimpleNamespace(type="web_search_result", url="https://a.example"),
                    SimpleNamespace(type="web_search_result", url="https://b.example"),
                ],
            ),
            SimpleNamespace(type="text", text="Acme builds widgets."),
        ],
    )
    client = FakeClient(resp)
    text, sources, usage = research(client, "research Acme")

    assert text == "Acme builds widgets."
    assert sources == ["https://a.example", "https://b.example"]
    assert usage.web_searches == 2
    tool = client.calls[0]["tools"][0]
    assert tool["type"] == "web_search_20260209"
    assert tool["name"] == "web_search"
    assert tool["max_uses"] == 5, "the research loop must be bounded (spec section 3)"


def test_research_emits_one_generation_span_for_the_whole_loop(traced_spans):
    response = SimpleNamespace(
        stop_reason="end_turn",
        usage=_usage(),
        content=[SimpleNamespace(type="text", text="Acme builds widgets.")],
    )

    research(FakeClient(response), "research Acme")
    tracing.flush_tracing()

    assert [span.name for span in traced_spans.get_finished_spans()] == [
        "llm.research"
    ]


def test_research_survives_a_search_error_block():
    """On a search error the API still returns 200 and content is a dict, not a list."""
    resp = SimpleNamespace(
        stop_reason="end_turn",
        usage=_usage(),
        content=[
            SimpleNamespace(type="web_search_tool_result", content={"error_code": "max_uses_exceeded"}),
            SimpleNamespace(type="text", text="Could not verify funding."),
        ],
    )
    text, sources, _ = research(FakeClient(resp), "research Acme")
    assert text == "Could not verify funding."
    assert sources == []


def test_research_resumes_on_pause_turn():
    """A continuation carries only new content, so the paused turn's findings must be kept."""
    paused = SimpleNamespace(
        stop_reason="pause_turn",
        usage=_usage(),
        content=[
            SimpleNamespace(
                type="web_search_tool_result",
                content=[SimpleNamespace(type="web_search_result", url="https://a.example")],
            ),
            SimpleNamespace(type="text", text="partial"),
        ],
    )
    done = SimpleNamespace(
        stop_reason="end_turn",
        usage=_usage(),
        content=[
            SimpleNamespace(
                type="web_search_tool_result",
                content=[
                    SimpleNamespace(type="web_search_result", url="https://a.example"),
                    SimpleNamespace(type="web_search_result", url="https://b.example"),
                ],
            ),
            SimpleNamespace(type="text", text="final"),
        ],
    )
    client = FakeClient([paused, done])
    text, sources, usage = research(client, "research Acme")

    assert text == "partial\nfinal", "text from before the pause must not be dropped"
    assert sources == ["https://a.example", "https://b.example"], "sources dedupe in first-seen order"
    assert len(client.calls) == 2
    assert usage.input_tokens == 20, "usage must accumulate across resumed turns"


def test_research_accumulates_the_open_assistant_turn_across_multiple_pauses():
    first = SimpleNamespace(stop_reason="pause_turn", usage=_usage(), content=[SimpleNamespace(type="text", text="one")])
    second = SimpleNamespace(stop_reason="pause_turn", usage=_usage(), content=[SimpleNamespace(type="text", text="two")])
    done = SimpleNamespace(stop_reason="end_turn", usage=_usage(), content=[SimpleNamespace(type="text", text="three")])
    client = FakeClient([first, second, done])

    research(client, "research Acme")

    assistant_content = client.calls[2]["messages"][1]["content"]
    assert [block.text for block in assistant_content] == ["one", "two"]


def test_research_gives_up_after_max_resumes():
    paused = SimpleNamespace(
        stop_reason="pause_turn", usage=_usage(), content=[SimpleNamespace(type="text", text="partial")]
    )
    client = FakeClient([paused] * 20)
    with pytest.raises(RuntimeError):
        research(client, "research Acme")


def test_research_raises_on_refusal():
    client = FakeClient(SimpleNamespace(stop_reason="refusal", usage=_usage(), content=[]))
    with pytest.raises(LLMRefusal):
        research(client, "research Acme")


def test_exhausted_resumes_carry_the_spend_already_billed():
    """Six paused turns each billed tokens and searches; giving up must not erase them."""
    paused = SimpleNamespace(
        stop_reason="pause_turn",
        usage=_usage(server_tool_use=SimpleNamespace(web_search_requests=1)),
        content=[SimpleNamespace(type="text", text="partial")],
    )
    client = FakeClient([paused] * 20)
    with pytest.raises(RuntimeError) as caught:
        research(client, "research Acme")

    spent = usage_of(caught.value)
    assert spent.input_tokens == 60, "every attempted turn billed and must be accounted for"
    assert spent.web_searches == 6


def test_a_sdk_error_mid_loop_carries_the_earlier_turns_spend():
    """The first turn's web searches are billed whether or not a resumed turn then fails."""

    class FailsAfterFirstTurn(FakeMessages):
        def create(self, **kwargs):
            self._recorder.append(kwargs)
            if len(self._recorder) == 1:
                return SimpleNamespace(
                    stop_reason="pause_turn",
                    usage=_usage(server_tool_use=SimpleNamespace(web_search_requests=3)),
                    content=[SimpleNamespace(type="text", text="partial")],
                )
            raise RuntimeError("529 overloaded")

    client = FakeClient(None)
    client.messages = FailsAfterFirstTurn(None, client.calls)

    with pytest.raises(RuntimeError, match="529 overloaded") as caught:
        research(client, "research Acme")

    spent = usage_of(caught.value)
    assert spent.input_tokens == 10
    assert spent.web_searches == 3


def test_a_refusal_carries_the_spend_of_the_refused_turn():
    client = FakeClient(SimpleNamespace(stop_reason="refusal", usage=_usage(), content=[]))
    with pytest.raises(LLMRefusal) as caught:
        research(client, "research Acme")
    assert usage_of(caught.value).input_tokens == 10


def test_usage_of_is_zero_for_an_error_that_billed_nothing():
    assert usage_of(RuntimeError("boom")).input_tokens == 0


def test_research_fails_when_the_report_is_truncated():
    """max_tokens is a normal stop reason, but the prose it leaves is a fragment, not a finding."""
    resp = SimpleNamespace(
        stop_reason="max_tokens",
        usage=_usage(),
        content=[
            SimpleNamespace(
                type="web_search_tool_result",
                content=[SimpleNamespace(type="web_search_result", url="https://a.example")],
            ),
            SimpleNamespace(type="text", text="Acme builds warehouse rob"),
        ],
    )
    with pytest.raises(LLMTruncated):
        research(FakeClient(resp), "research Acme")


def test_a_truncated_research_turn_carries_the_spend_already_billed():
    """The searches ran and the tokens were spent, so failing the call must not erase them."""
    paused = SimpleNamespace(
        stop_reason="pause_turn",
        usage=_usage(server_tool_use=SimpleNamespace(web_search_requests=2)),
        content=[SimpleNamespace(type="text", text="partial")],
    )
    truncated = SimpleNamespace(
        stop_reason="max_tokens",
        usage=_usage(server_tool_use=SimpleNamespace(web_search_requests=3)),
        content=[SimpleNamespace(type="text", text="more")],
    )
    with pytest.raises(LLMTruncated) as caught:
        research(FakeClient([paused, truncated]), "research Acme")

    spent = usage_of(caught.value)
    assert spent.input_tokens == 20, "both turns billed and must be accounted for"
    assert spent.web_searches == 5


def test_research_budgets_for_thinking_and_the_search_results():
    """Thinking is on by default at high effort, and max_tokens caps it alongside the report."""
    client = FakeClient(SimpleNamespace(stop_reason="end_turn", usage=_usage(), content=[]))
    research(client, "research Acme")
    assert client.calls[0]["max_tokens"] >= 16384
    assert "thinking" not in client.calls[0], "thinking returns 400 on claude-opus-5"


def test_extract_fails_when_the_structured_output_is_truncated():
    """A truncated structured call parses to nothing, so it must not read as a successful extraction."""
    client = FakeClient(SimpleNamespace(stop_reason="max_tokens", parsed_output=None, usage=_usage()))
    with pytest.raises(LLMTruncated) as caught:
        extract(client, "extract the person", Person)
    assert usage_of(caught.value).input_tokens == 10
