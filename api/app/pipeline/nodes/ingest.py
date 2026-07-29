import re

import httpx

from app.pipeline.events import Usage
from app.pipeline.llm import LLMError, extract
from app.pipeline.state import JobState, ParsedJD

INGEST_PROMPT = """Extract the structured fields from this job posting.

Rules:
- company and role are required. If the posting does not name them, use your best reading of the text rather than inventing a placeholder.
- requirements: the concrete skills and experience the posting asks for, one per item, in the posting's own words.
- questions: only application questions the candidate must answer in the application form. Do not invent questions. If the posting has none, return an empty list.
- For each question, record any stated limit: word_limit for "200 words max", char_limit for "1500 characters maximum". Leave both null when no limit is stated.

Job posting:
---
{source}
---"""

_SCRIPT_STYLE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE)
_TAGS = re.compile(r"<[^>]+>")
_BLANK_LINES = re.compile(r"\n{3,}")


def fetch_url(url: str, client: httpx.Client | None = None) -> str:
    """Fetch a posting and reduce it to text. Raises on any transport or status error."""
    owned = client is None
    client = client or httpx.Client(timeout=20, follow_redirects=True)
    try:
        resp = client.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; TailorBot/0.1)"})
        resp.raise_for_status()
        body = _SCRIPT_STYLE.sub(" ", resp.text)
        body = _TAGS.sub("\n", body)
        return _BLANK_LINES.sub("\n\n", body).strip()
    finally:
        if owned:
            client.close()


def ingest_node(state: JobState, llm_client, http_client: httpx.Client | None = None) -> tuple[JobState, Usage]:
    """Turn a URL or pasted text into a ParsedJD. Never raises; failures land on state."""
    source = state.source_value
    if state.source_kind == "url":
        try:
            source = fetch_url(state.source_value, client=http_client)
        except (httpx.HTTPError, httpx.InvalidURL):
            # Paste is first-class and boards block scrapers, so a blocked fetch is not a run failure.
            # Hand the model the URL itself; it usually still carries the company and role.
            source = state.source_value

    try:
        parsed, usage = extract(llm_client, INGEST_PROMPT.format(source=source), ParsedJD)
    except LLMError as exc:
        return state.model_copy(update={"failed_node": "ingest", "error": str(exc)}), Usage.zero()

    return state.model_copy(update={"parsed": parsed, "failed_node": None, "error": None}), usage
