from functools import lru_cache

import anthropic
from pydantic import BaseModel

from app.config import settings
from app.pipeline.events import Usage
from app.tracing import trace_generation

MAX_PAUSE_RESUMES = 5


class LLMError(Exception):
    pass


class LLMRefusal(LLMError):
    """Safety classifiers declined the request. HTTP was 200 and content is empty or partial."""


class LLMTruncated(LLMError):
    """The turn hit max_tokens before finishing, so its content is a fragment rather than an answer.

    HTTP was 200 and the content reads like a complete response, which is exactly why this fails loudly:
    a half-written brief shaped into a typed result is indistinguishable from a good one downstream.
    """


def _with_usage(exc: Exception, usage: Usage) -> Exception:
    """Record spend already billed on the failure that ends a call.

    A turn that billed tokens and web searches is billed whether or not a later turn fails, and the
    raw counts exist so a report can recompute cost. Losing them on the failure path would undercount
    real spend, so the caller recovers them with usage_of.
    """
    exc.partial_usage = usage
    return exc


def usage_of(exc: Exception) -> Usage:
    """Spend already billed before exc was raised, or zero when the failure billed nothing."""
    return getattr(exc, "partial_usage", None) or Usage.zero()


def add_usage(exc: Exception, usage: Usage) -> Exception:
    return _with_usage(exc, usage + usage_of(exc))


@lru_cache(maxsize=1)
def get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


def extract(
    client,
    prompt: str,
    schema: type[BaseModel],
    max_tokens: int = 4096,
    effort: str = "low",
    model: str | None = None,
):
    """One structured-output call. Returns the validated model plus its usage.

    Effort defaults to low: extraction is well scoped, and low is unusually strong on this model.
    Sampling parameters are never sent; they return 400.

    `model` defaults to the generation model. Only the eval judge overrides it, so that the model
    grading an answer is not the model that wrote it.
    """
    with trace_generation(
        "llm.extract",
        model or settings.anthropic_model,
        prompt,
    ) as span:
        resp = client.messages.parse(
            model=model or settings.anthropic_model,
            max_tokens=max_tokens,
            output_format=schema,
            output_config={"effort": effort},
            messages=[{"role": "user", "content": prompt}],
        )
        usage = Usage.from_response(resp)
        if resp.stop_reason == "refusal":
            span.finish(None, usage, "refusal")
            raise _with_usage(
                LLMRefusal(
                    "model declined the extraction request: "
                    f"{getattr(resp, 'stop_details', None)}"
                ),
                usage,
            )
        if resp.stop_reason == "max_tokens":
            span.finish(None, usage, f"truncated at {max_tokens} tokens")
            raise _with_usage(
                LLMTruncated(
                    f"extraction hit the {max_tokens} token cap before finishing"
                ),
                usage,
            )
        span.finish(resp.parsed_output, usage)
    return resp.parsed_output, usage


def research(client, prompt: str, max_uses: int = 5, max_tokens: int = 16384):
    """Bounded ReAct-style loop over the server-side web search tool (spec section 3).

    max_uses is the iteration cap. Returns (joined text, deduplicated source urls, summed usage).

    max_tokens has to cover thinking, the web_search_tool_result blocks, and a 400 word report together,
    since thinking is on by default at high effort on this model and the cap spans all three. It stays
    inside the range a non-streaming request can finish before the SDK's own timeout.
    """
    messages = [{"role": "user", "content": prompt}]
    total = Usage.zero()
    # A paused turn's content is dropped from the continuation response, so every turn is collected
    # here rather than read off the final one.
    chunks: list[str] = []
    sources: list[str] = []
    paused_content: list = []

    with trace_generation(
        "llm.research",
        settings.anthropic_model,
        prompt,
    ) as span:
        for _ in range(MAX_PAUSE_RESUMES + 1):
            try:
                resp = client.messages.create(
                    model=settings.anthropic_model,
                    max_tokens=max_tokens,
                    tools=[
                        {
                            "type": "web_search_20260209",
                            "name": "web_search",
                            "max_uses": max_uses,
                        }
                    ],
                    messages=messages,
                )
            except Exception as exc:
                _with_usage(exc, total)
                span.finish(None, total, str(exc))
                raise
            total = total + Usage.from_response(resp)

            if resp.stop_reason == "refusal":
                span.finish(None, total, "refusal")
                raise _with_usage(
                    LLMRefusal(
                        "model declined the research request: "
                        f"{getattr(resp, 'stop_details', None)}"
                    ),
                    total,
                )
            if resp.stop_reason == "max_tokens":
                span.finish(None, total, f"truncated at {max_tokens} tokens")
                raise _with_usage(
                    LLMTruncated(
                        f"research hit the {max_tokens} token cap before finishing"
                    ),
                    total,
                )

            text = _text_of(resp)
            if text:
                chunks.append(text)
            for url in _sources_of(resp):
                if url not in sources:
                    sources.append(url)

            if resp.stop_reason != "pause_turn":
                output = "\n".join(chunks)
                span.finish(output, total)
                return output, sources, total

            paused_content.extend(resp.content)
            messages = [
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": paused_content},
            ]

        span.finish(
            None,
            total,
            f"still paused after {MAX_PAUSE_RESUMES} resumes",
        )

    raise _with_usage(
        RuntimeError(f"research still paused after {MAX_PAUSE_RESUMES} resumes"),
        total,
    )


def _text_of(resp) -> str:
    return "\n".join(b.text for b in resp.content if getattr(b, "type", None) == "text").strip()


def _sources_of(resp) -> list[str]:
    urls: list[str] = []
    for block in resp.content:
        if getattr(block, "type", None) != "web_search_tool_result":
            continue
        # On success .content is a list of results; on error it is a single error object.
        if not isinstance(block.content, list):
            continue
        for result in block.content:
            url = getattr(result, "url", None)
            if url and url not in urls:
                urls.append(url)
    return urls
