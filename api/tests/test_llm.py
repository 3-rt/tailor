from types import SimpleNamespace

import pytest
from pydantic import BaseModel

from app.pipeline.llm import LLMRefusal, extract, research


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
