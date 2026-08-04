import json
import uuid

import pytest
from langfuse import Langfuse
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from app import tracing
from app.pipeline.events import Usage


@pytest.fixture()
def spans():
    """Use a real Langfuse client with an in-memory exporter and no network."""
    exporter = InMemorySpanExporter()
    client = Langfuse(
        public_key=f"pk-lf-test-{uuid.uuid4()}",
        secret_key="sk-lf-test",
        span_exporter=exporter,
        tracing_enabled=True,
    )
    tracing.reset_tracing()
    tracing.configure_tracing(client=client)
    yield exporter
    client.shutdown()
    tracing.reset_tracing()


def _names(exporter):
    tracing.flush_tracing()
    return [span.name for span in exporter.get_finished_spans()]


def test_tracing_is_off_until_configured():
    tracing.reset_tracing()
    assert tracing.tracing_enabled() is False


def test_a_run_produces_a_nested_span_tree(spans):
    with tracing.trace_run("job-1", "text"), tracing.trace_node("draft") as node:
        with tracing.trace_generation(
            "llm.extract",
            "claude-opus-5",
            "prompt",
        ) as generation:
            generation.finish("an answer", Usage(10, 5, 0, 0, 0))
        node.finish(Usage(10, 5, 0, 0, 0), None)

    assert _names(spans) == ["llm.extract", "node.draft", "pipeline.run"]


def test_the_generation_span_carries_the_model_and_usage(spans):
    with tracing.trace_run("job-1", "text"), tracing.trace_generation(
        "llm.extract",
        "claude-opus-5",
        "prompt",
    ) as generation:
        generation.finish("out", Usage(100, 20, 5, 3, 1))

    tracing.flush_tracing()
    span = next(
        item for item in spans.get_finished_spans() if item.name == "llm.extract"
    )
    assert span.attributes["langfuse.observation.type"] == "generation"
    usage = json.loads(span.attributes["langfuse.observation.usage_details"])
    assert usage["input"] == 100
    assert usage["output"] == 20
    assert usage["cache_read_input_tokens"] == 5
    assert usage["web_searches"] == 1


def test_a_failing_node_is_marked_on_the_span(spans):
    with tracing.trace_run("job-1", "text"), tracing.trace_node("research") as node:
        node.finish(None, "model declined the research request")

    tracing.flush_tracing()
    span = next(
        item for item in spans.get_finished_spans() if item.name == "node.research"
    )
    assert span.attributes["langfuse.observation.level"] == "ERROR"


def test_nothing_is_recorded_when_tracing_is_off():
    tracing.reset_tracing()
    with tracing.trace_run("job-1", "text"), tracing.trace_node("draft") as node:
        node.finish(Usage.zero(), None)
    assert tracing.tracing_enabled() is False


def test_a_broken_tracing_client_never_breaks_the_caller():
    """A Langfuse outage must never interrupt pipeline work."""

    class Exploding:
        def start_as_current_observation(self, **kwargs):
            raise RuntimeError("langfuse is down")

        def flush(self):
            raise RuntimeError("langfuse is down")

    tracing.reset_tracing()
    tracing.configure_tracing(client=Exploding())
    reached = False
    with tracing.trace_run("job-1", "text"), tracing.trace_node("draft") as node:
        node.finish(Usage.zero(), None)
        reached = True
    tracing.flush_tracing()
    assert reached, "the pipeline body must run even when tracing explodes"
    tracing.reset_tracing()


def test_configure_is_idempotent(spans):
    before = tracing.tracing_enabled()
    tracing.configure_tracing()
    assert tracing.tracing_enabled() == before
