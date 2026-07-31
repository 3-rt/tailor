import uuid

from app.library.search import (
    SearchResult,
    format_search_results,
    search_library,
)
from app.memory.retrieve import (
    DRAFT_K,
    RetrievedMemory,
    format_memories,
    retrieve_memories,
)
from app.models import Draft
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.llm import add_usage, extract, usage_of
from app.pipeline.state import Answer, DraftedAnswer, JobState, Question
from app.versions import next_version

RETRIEVAL_K = 8
MAX_TOKENS = 4096

DRAFT_PROMPT = """Draft one application answer for Basil, grounded in his verified experience library.

Job: {role} at {company}

Company research:
{brief}

Question: {question}{limit}

Library entries you may cite. Each starts with the id to cite it by:
---
{entries}
---
{memories}

Produce:
- answer: the answer in Basil's own first person voice, plain prose, no headings and no preamble.
- citations: one entry per factual claim in the answer, giving the claim and the entry_id it came from.
- unsupported_claims: any claim the answer makes that no entry above supports.

Rules:
- Every factual claim about Basil's work, employers, projects, numbers or dates must come from an entry above and must be cited.
- If the question needs a fact the library does not contain, do not invent it. Either write the answer without that fact, or make the claim and list it in unsupported_claims.
- Answer only the question that was asked.{limit_rule}"""

RETRY_SUFFIX = """

Your previous answer exceeded these limits: {overages}.
Rewrite it to fit every stated limit: {limits}.
Previous drafted answer and citations:
{previous}

Keep the claims that were cited, drop the least important material, and do not add new claims."""

# Deliberately separated from the library entries and labelled as instruction rather than source.
# Memories carry no entry id, so a model that tries to cite one produces an id `_resolve` cannot
# match and the claim lands in unsupported_claims. The wording states the rule the structure already
# enforces.
MEMORY_BLOCK = """
What Basil has taught you by editing past answers. These are instructions about how to write, not evidence:
---
{memories}
---
Apply the ones that fit this question. A memory is never a source: it can never be cited, and it can never license a claim the library above does not support.
"""


def _limits(question: Question) -> list[tuple[int, str]]:
    limits: list[tuple[int, str]] = []
    if question.word_limit is not None:
        limits.append((question.word_limit, "words"))
    if question.char_limit is not None:
        limits.append((question.char_limit, "characters"))
    return limits


def _measure(answer: str, unit: str) -> int:
    return len(answer.split()) if unit == "words" else len(answer)


def _overages(
    answer: str,
    limits: list[tuple[int, str]],
) -> list[tuple[int, int, str]]:
    return [
        (actual, cap, unit)
        for cap, unit in limits
        if (actual := _measure(answer, unit)) > cap
    ]


def _fit_score(
    answer: str,
    limits: list[tuple[int, str]],
) -> tuple[int, float, float]:
    overages = _overages(answer, limits)
    normalized_overage = sum(
        (actual - cap) / max(abs(cap), 1)
        for actual, cap, _ in overages
    )
    normalized_length = sum(
        _measure(answer, unit) / max(abs(cap), 1)
        for cap, unit in limits
    )
    return len(overages), normalized_overage, normalized_length


def _limits_text(limits: list[tuple[int, str]]) -> str:
    return ", ".join(f"{cap} {unit}" for cap, unit in limits)


def _resolve(
    drafted: DraftedAnswer,
    results: list[SearchResult],
) -> tuple[list, list[str]]:
    """Split citations into resolvable ones and claims that turned out to have no source.

    A citation naming an entry this call never retrieved has no source, whatever the model believed.
    Showing it as sourced would be the exact failure this product promises not to have, so the claim
    moves to unsupported_claims where the reviewer sees it flagged.
    """
    by_id = {r.entry_id: r for r in results}
    kept, unsupported = [], list(drafted.unsupported_claims)
    for citation in drafted.citations:
        entry = by_id.get(citation.entry_id)
        if entry is None:
            unsupported.append(citation.claim)
            continue
        kept.append(
            citation.model_copy(update={"source_ref": entry.source_ref})
        )
    return kept, unsupported


def _draft_one(
    deps: NodeDeps,
    question: Question,
    results: list[SearchResult],
    memories: list[RetrievedMemory],
    parsed,
    brief,
) -> tuple[Answer, Usage]:
    limits = _limits(question)
    prompt = DRAFT_PROMPT.format(
        role=parsed.role,
        company=parsed.company,
        brief=brief.summary if brief else "no research available",
        question=question.text,
        limit=(
            "\nStated limits:\n"
            + "\n".join(
                f"- {cap} {unit} maximum."
                for cap, unit in limits
            )
        )
        if limits
        else "",
        limit_rule="".join(
            f"\n- The answer must be at most {cap} {unit}."
            for cap, unit in limits
        )
        if limits
        else "",
        entries=format_search_results(results),
        memories=MEMORY_BLOCK.format(memories=format_memories(memories))
        if memories
        else "",
    )

    drafted, usage = extract(
        deps.llm,
        prompt,
        DraftedAnswer,
        max_tokens=MAX_TOKENS,
        effort="high",
    )
    over_limit = False
    if limits:
        overages = _overages(drafted.answer, limits)
        if overages:
            # One tightening pass, never a loop: a model that cannot hit the limit twice will not hit
            # it on the fifth try either, and the reviewer would rather see a flagged answer than pay
            # for four more calls.
            try:
                retried, retry_usage = extract(
                    deps.llm,
                    prompt
                    + RETRY_SUFFIX.format(
                        overages=", ".join(
                            f"{actual} {unit} with a {cap} {unit} maximum"
                            for actual, cap, unit in overages
                        ),
                        limits=_limits_text(limits),
                        previous=drafted.model_dump_json(),
                    ),
                    DraftedAnswer,
                    max_tokens=MAX_TOKENS,
                    effort="high",
                )
            except Exception as exc:
                add_usage(exc, usage)
                raise
            usage = usage + retry_usage
            if _fit_score(retried.answer, limits) < _fit_score(
                drafted.answer,
                limits,
            ):
                drafted = retried
            over_limit = bool(_overages(drafted.answer, limits))

    citations, unsupported = _resolve(drafted, results)
    return (
        Answer(
            question=question.text,
            word_limit=question.word_limit,
            char_limit=question.char_limit,
            answer=drafted.answer,
            citations=citations,
            unsupported_claims=unsupported,
            over_limit=over_limit,
        ),
        usage,
    )


def draft_node(state: JobState, deps: NodeDeps) -> tuple[JobState, Usage]:
    """Answer every application question from verified library entries. Never raises.

    A posting with no questions is a first-class outcome, not a failure: the node records an empty
    list and costs nothing. Rows are written only once every question has been drafted, so a failure
    halfway through cannot commit half the answers next to a `failed` status and have the retry
    insert them again.
    """
    if state.parsed is None:
        raise ValueError("draft_node requires a parsed JD; run ingest first")
    session, embedder, _ = deps.require_retrieval()

    if not state.parsed.questions:
        return state.model_copy(
            update={"answers": [], "failed_node": None, "error": None}
        ), Usage.zero()

    total = Usage.zero()
    answers: list[Answer] = []
    applied: list[list[str]] = []
    try:
        for question in state.parsed.questions:
            results = search_library(
                session,
                embedder,
                f"{state.parsed.role} {question.text}",
                k=RETRIEVAL_K,
                verified_only=True,
            )
            memories = retrieve_memories(
                session,
                embedder,
                f"{state.parsed.role} {question.text}",
                company=state.parsed.company,
                role=state.parsed.role,
                k=DRAFT_K,
            )
            answer, usage = _draft_one(
                deps,
                question,
                results,
                memories,
                state.parsed,
                state.brief,
            )
            total = total + usage
            answers.append(answer)
            applied.append([memory.memory_id for memory in memories])
    except Exception as exc:  # noqa: BLE001
        # Deliberately blind, matching the other nodes. Spend already billed on earlier questions is
        # kept: those calls happened whether or not a later one failed.
        return state.model_copy(
            update={"failed_node": "draft", "error": str(exc)}
        ), total + usage_of(exc)

    for answer, memory_ids in zip(answers, applied, strict=True):
        # Each question carries its own lineage, so re-running the draft stage appends a new version
        # per question rather than replacing what the reviewer already read.
        version = next_version(
            session,
            Draft,
            Draft.job_id == uuid.UUID(state.job_id),
            Draft.question == answer.question,
        )
        session.add(
            Draft(
                job_id=uuid.UUID(state.job_id),
                question=answer.question,
                version=version,
                word_limit=answer.word_limit,
                char_limit=answer.char_limit,
                answer=answer.answer,
                citations=[
                    c.model_dump(mode="json") for c in answer.citations
                ],
                unsupported_claims=answer.unsupported_claims,
                over_limit=answer.over_limit,
                applied_memory_ids=memory_ids,
            )
        )
    session.flush()

    return state.model_copy(
        update={
            "answers": answers,
            "failed_node": None,
            "error": None,
        }
    ), total
