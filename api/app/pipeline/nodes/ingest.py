import ipaddress
import re
import socket
from urllib.parse import urljoin, urlsplit

import httpx

from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.llm import extract, usage_of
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

MAX_REDIRECTS = 5
# A posting is a page of prose. Anything past this is a scrape gone wrong, and the body ends up inside a
# prompt, so the ceiling protects the worker's memory and the model's context window alike.
MAX_BODY_BYTES = 2_000_000
# A JS-rendered board is a div and a script tag, which strips to nothing, and an interstitial is barely
# more. A real posting is a page of prose, so anything under this is a shell rather than a short posting.
# The floor matters because an empty prompt makes the model invent a company and role that save_checkpoint
# would then promote onto the job row; treating the page as blocked degrades to the source text instead.
MIN_BODY_CHARS = 200
# text/* plus the one xhtml flavour boards actually serve. A pdf or an image is not a readable posting.
TEXTUAL_MEDIA_TYPES = ("application/xhtml+xml",)


class BlockedURL(httpx.HTTPError):
    """The target is not a public http(s) page, so the worker must not fetch it.

    Subclasses HTTPError so ingest_node treats it exactly like any other blocked fetch.
    """


def _resolve(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        # UnicodeError covers an over-long or otherwise invalid IDNA label, which never reaches DNS.
        raise BlockedURL(f"could not resolve {host}") from exc
    return [info[4][0] for info in infos]


def _assert_public(url: str) -> str:
    """Refuse anything that is not a public http(s) page.

    A posting url is also a request the worker makes from inside a private network, so loopback,
    private, link-local, and otherwise reserved addresses are rejected before the connection.
    """
    # urlsplit and the hostname and port properties all raise a bare ValueError on a malformed
    # authority such as http://[::1 or an out-of-range port. Any string starting with http:// is
    # classified as a url, so those are reachable from pasted input and must degrade to paste.
    try:
        parts = urlsplit(url)
        scheme, hostname, port = parts.scheme, parts.hostname, parts.port
    except ValueError as exc:
        raise BlockedURL(f"refusing to fetch a malformed url: {url}") from exc

    if scheme not in ("http", "https"):
        raise BlockedURL(f"refusing to fetch a non-http(s) url: {url}")
    if not hostname:
        raise BlockedURL(f"refusing to fetch a url with no host: {url}")
    port = port or (443 if scheme == "https" else 80)

    addresses = _resolve(hostname, port)
    if not addresses:
        raise BlockedURL(f"could not resolve {hostname}")
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise BlockedURL(f"refusing to fetch {hostname}: unparseable address {address}") from exc
        if not ip.is_global or ip.is_multicast:
            raise BlockedURL(f"refusing to fetch {hostname}: resolves to non-public address {ip}")
    return addresses[0]


def _assert_textual(resp: httpx.Response) -> None:
    """Refuse a body the model cannot read as a posting.

    A server that states no content-type is given the benefit of the doubt; the byte ceiling still
    bounds whatever it sends.
    """
    media_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type and not (media_type.startswith("text/") or media_type in TEXTUAL_MEDIA_TYPES):
        raise BlockedURL(f"refusing to fetch {resp.url}: content-type {media_type} is not text")


def _read_capped(resp: httpx.Response) -> str:
    """Read a streamed body under the byte ceiling.

    An oversized page is treated as blocked rather than truncated: half a posting parses into a
    confidently wrong ParsedJD, whereas a blocked fetch falls back to the source text the user gave.
    """
    declared = resp.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BODY_BYTES:
        raise BlockedURL(f"refusing to fetch {resp.url}: content-length {declared} exceeds {MAX_BODY_BYTES} bytes")

    chunks: list[bytes] = []
    size = 0
    for chunk in resp.iter_bytes():
        size += len(chunk)
        if size > MAX_BODY_BYTES:
            raise BlockedURL(f"refusing to fetch {resp.url}: body exceeds {MAX_BODY_BYTES} bytes")
        chunks.append(chunk)
    # resp.encoding falls back to utf-8 for a missing or unknown charset, so this cannot raise.
    return b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")


def fetch_url(url: str, client: httpx.Client | None = None) -> str:
    """Fetch a posting and reduce it to text. Raises on any transport, status, or policy error.

    Redirects are followed by hand and capped, because every hop is a new destination that has to
    clear the same public-address check as the original url. The body is streamed under a byte
    ceiling instead of being materialized whole, since a timeout bounds time and not size.
    """
    owned = client is None
    client = client or httpx.Client(timeout=20)
    try:
        for _ in range(MAX_REDIRECTS + 1):
            address = _assert_public(url)
            original = httpx.URL(url)
            headers = {
                "Host": original.netloc.decode("ascii"),
                "User-Agent": "Mozilla/5.0 (compatible; TailorBot/0.1)",
            }
            extensions = {"sni_hostname": original.host.encode("ascii")} if original.scheme == "https" else {}
            with client.stream(
                "GET",
                original.copy_with(host=address),
                headers=headers,
                extensions=extensions,
                follow_redirects=False,
            ) as resp:
                if resp.has_redirect_location:
                    url = urljoin(url, resp.headers["location"])
                    continue
                resp.raise_for_status()
                _assert_textual(resp)
                text = _read_capped(resp)
            body = _SCRIPT_STYLE.sub(" ", text)
            body = _TAGS.sub("\n", body)
            body = _BLANK_LINES.sub("\n\n", body).strip()
            if len(body) < MIN_BODY_CHARS:
                raise BlockedURL(f"refusing to use {url}: only {len(body)} characters of text, not a posting")
            return body
        raise BlockedURL(f"more than {MAX_REDIRECTS} redirects starting from {url}")
    finally:
        if owned:
            client.close()


def ingest_node(
    state: JobState, deps: NodeDeps, http_client: httpx.Client | None = None
) -> tuple[JobState, Usage]:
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
        parsed, usage = extract(deps.llm, INGEST_PROMPT.format(source=source), ParsedJD)
    except Exception as exc:  # noqa: BLE001
        # Deliberately blind: a rate limit or transport error from the SDK is not an LLMError, and
        # letting one escape would hard-fail the run, which is exactly what this node promises never
        # to do. run_pipeline's own boundary stays the backstop for anything worse.
        return state.model_copy(update={"failed_node": "ingest", "error": str(exc)}), usage_of(exc)

    return state.model_copy(update={"parsed": parsed, "failed_node": None, "error": None}), usage
