import logging
import sys
from contextlib import contextmanager

from app.config import settings
from app.pipeline.events import Usage

log = logging.getLogger("tailor.tracing")

_client = None


def configure_tracing(client=None) -> None:
    """Configure Langfuse once, or leave tracing disabled without credentials."""
    global _client
    if _client is not None:
        return
    if client is not None:
        _client = client
        return
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        return
    try:
        from langfuse import Langfuse

        _client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
    except Exception:
        log.exception("langfuse setup failed; continuing without tracing")
        _client = None


def reset_tracing() -> None:
    global _client
    _client = None


def tracing_enabled() -> bool:
    return _client is not None


def _usage_details(usage: Usage | None) -> dict[str, int] | None:
    if usage is None:
        return None
    return {
        "input": usage.input_tokens,
        "output": usage.output_tokens,
        "cache_read_input_tokens": usage.cache_read_tokens,
        "cache_creation_input_tokens": usage.cache_write_tokens,
        "web_searches": usage.web_searches,
    }


class _Handle:
    """Wrap a span so callers never need to handle tracing failures."""

    def __init__(self, span=None):
        self.span = span

    def _update(self, **kwargs) -> None:
        if self.span is None:
            return
        try:
            self.span.update(**kwargs)
        except Exception:
            log.debug("span update failed", exc_info=True)

    def finish(
        self,
        usage: Usage | None = None,
        error: str | None = None,
    ) -> None:
        if error is not None:
            self._update(
                level="ERROR",
                status_message=error,
                usage_details=_usage_details(usage),
            )
            return
        self._update(usage_details=_usage_details(usage))


class _GenerationHandle(_Handle):
    def finish(
        self,
        output=None,
        usage: Usage | None = None,
        error: str | None = None,
    ) -> None:
        if error is not None:
            self._update(
                level="ERROR",
                status_message=error,
                usage_details=_usage_details(usage),
            )
            return
        self._update(output=output, usage_details=_usage_details(usage))


@contextmanager
def _observation(handle_class, **kwargs):
    """Yield a working or inert observation without swallowing caller errors."""
    if _client is None:
        yield handle_class(None)
        return

    manager = None
    span = None
    try:
        manager = _client.start_as_current_observation(**kwargs)
        span = manager.__enter__()
    except Exception:
        log.debug(
            "could not start span %s",
            kwargs.get("name"),
            exc_info=True,
        )
        manager = None
        span = None

    try:
        yield handle_class(span)
    except BaseException:
        if manager is not None:
            try:
                manager.__exit__(*sys.exc_info())
            except Exception:
                log.debug("span exit failed", exc_info=True)
            manager = None
        raise
    finally:
        if manager is not None:
            try:
                manager.__exit__(None, None, None)
            except Exception:
                log.debug("span exit failed", exc_info=True)


@contextmanager
def trace_run(job_id: str, source_kind: str):
    """Open the root observation for one pipeline run."""
    with _observation(
        _Handle,
        name="pipeline.run",
        as_type="chain",
        input={"job_id": job_id, "source_kind": source_kind},
    ) as handle:
        propagation = None
        try:
            from langfuse import propagate_attributes

            propagation = propagate_attributes(
                session_id=job_id,
                tags=["pipeline"],
            )
            propagation.__enter__()
        except Exception:
            log.debug("could not propagate trace attributes", exc_info=True)
            propagation = None
        try:
            yield handle
        finally:
            if propagation is not None:
                try:
                    propagation.__exit__(None, None, None)
                except Exception:
                    log.debug(
                        "attribute propagation exit failed",
                        exc_info=True,
                    )


@contextmanager
def trace_node(name: str):
    with _observation(_Handle, name=f"node.{name}", as_type="span") as handle:
        yield handle


@contextmanager
def trace_generation(name: str, model: str, prompt: str):
    with _observation(
        _GenerationHandle,
        name=name,
        as_type="generation",
        model=model,
        input=prompt,
    ) as handle:
        yield handle


def flush_tracing() -> None:
    """Flush queued spans without exposing Langfuse failures to the worker."""
    if _client is None:
        return
    try:
        _client.flush()
    except Exception:
        log.debug("langfuse flush failed", exc_info=True)
