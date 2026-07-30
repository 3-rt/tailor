from functools import lru_cache

import anthropic
from pydantic import BaseModel

from app.config import settings
from app.pipeline.events import Usage

MAX_PAUSE_RESUMES = 5


class LLMError(Exception):
    pass


class LLMRefusal(LLMError):
    """Safety classifiers declined the request. HTTP was 200 and content is empty or partial."""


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


@lru_cache(maxsize=1)
def get_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=settings.anthropic_api_key)


def extract(client, prompt: str, schema: type[BaseModel], max_tokens: int = 4096, effort: str = "low"):
    """One structured-output call. Returns the validated model plus its usage.

    Effort defaults to low: extraction is well scoped, and low is unusually strong on this model.
    Sampling parameters are never sent; they return 400.
    """
    resp = client.messages.parse(
        model=settings.anthropic_model,
        max_tokens=max_tokens,
        output_format=schema,
        output_config={"effort": effort},
        messages=[{"role": "user", "content": prompt}],
    )
    if resp.stop_reason == "refusal":
        # A refusal still billed the turn, so the counts travel with the error.
        raise _with_usage(
            LLMRefusal(f"model declined the extraction request: {getattr(resp, 'stop_details', None)}"),
            Usage.from_response(resp),
        )
    return resp.parsed_output, Usage.from_response(resp)


def research(client, prompt: str, max_uses: int = 5, max_tokens: int = 8192):
    """Bounded ReAct-style loop over the server-side web search tool (spec section 3).

    max_uses is the iteration cap. Returns (joined text, deduplicated source urls, summed usage).
    """
    messages = [{"role": "user", "content": prompt}]
    total = Usage.zero()
    # A paused turn's content is dropped from the continuation response, so every turn is collected
    # here rather than read off the final one.
    chunks: list[str] = []
    sources: list[str] = []

    for _ in range(MAX_PAUSE_RESUMES + 1):
        try:
            resp = client.messages.create(
                model=settings.anthropic_model,
                max_tokens=max_tokens,
                tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": max_uses}],
                messages=messages,
            )
        except Exception as exc:
            # An SDK error on a resumed turn does not un-bill the turns before it.
            _with_usage(exc, total)
            raise
        total = total + Usage.from_response(resp)

        if resp.stop_reason == "refusal":
            raise _with_usage(
                LLMRefusal(f"model declined the research request: {getattr(resp, 'stop_details', None)}"), total
            )

        text = _text_of(resp)
        if text:
            chunks.append(text)
        for url in _sources_of(resp):
            if url not in sources:
                sources.append(url)

        if resp.stop_reason != "pause_turn":
            return "\n".join(chunks), sources, total

        # The server-side loop hit its iteration limit mid-turn. Re-send with the paused turn appended;
        # the API resumes on its own, so no extra user message is added.
        messages = [{"role": "user", "content": prompt}, {"role": "assistant", "content": resp.content}]

    raise _with_usage(RuntimeError(f"research still paused after {MAX_PAUSE_RESUMES} resumes"), total)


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
