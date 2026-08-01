from dataclasses import dataclass, field

from pydantic import BaseModel, Field, ValidationError

from app.config import settings
from app.evals.corpus import EvalCase, VoiceSample
from app.library.search import SearchResult
from app.pipeline.events import Usage
from app.pipeline.llm import LLMTruncated, add_usage, extract, usage_of
from app.pipeline.state import Answer

AXES = ("grounding", "voice", "coverage")
MIN_VOICE_SAMPLES = 3
MAX_TOKENS = 2048
RETRY_MAX_TOKENS = 4096

SCALE = """Score on this 1 to 5 scale and give a one or two sentence rationale naming the specific
text that drove the score:
5 - fully meets the bar described below, no exceptions found.
4 - meets the bar with one minor exception.
3 - partially meets the bar; a reviewer would want changes.
2 - largely fails the bar.
1 - fails the bar in the specific way called out as the worst case."""

GROUNDING_PROMPT = """You are auditing whether a job-application answer is grounded in a verified
experience library. Be strict and literal: your job is to catch claims a reader would believe that
the library does not actually support.

AXIS: grounding

The question that was asked:
{question}

The answer that was produced:
{answer}

The claims the system says it cited, each with the library entry it points at:
{citations}

The claims the system already flagged as unsupported:
{unsupported}

The full set of library entries that were available. Nothing outside this set is evidence:
---
{entries}
---

Judge only this: does every factual claim about the candidate trace to an entry above that actually
states it?
- A cited claim whose entry does not actually support it is the worst failure. So is a confident
  factual claim that is neither cited nor listed as flagged.
- A claim correctly listed as flagged is the system working as designed. Do not penalise it.
- Opinions, motivation and forward-looking statements are not factual claims. Do not penalise them.

{scale}
A score of 1 means at least one confident factual claim about the candidate has no support anywhere
in the entries and was not flagged."""

VOICE_PROMPT = """You are judging whether a job-application answer sounds like the same person who
wrote the accepted answers below.

AXIS: voice

Accepted answers this candidate previously approved, which define the target voice:
---
{samples}
---

The question that was asked:
{question}

The answer to judge:
{answer}

Judge only voice: sentence rhythm, directness, level of concreteness, how the answer opens and
closes, and whether it uses the same register. Ignore whether the content is correct or whether it
answers the question well; other axes cover that.

{scale}
A score of 1 means the answer reads as though a different person, or a generic assistant, wrote it."""

COVERAGE_PROMPT = """You are judging whether a job-application answer engages with what this
specific posting asked for.

AXIS: coverage

Company: {company}
Role: {role}

What the posting states it wants:
---
{requirements}
---

The question that was asked:
{question}

The answer to judge:
{answer}

Judge only coverage: does the answer connect the candidate's experience to the requirements above,
or would it read identically if it had been sent to any other company? Do not reward name-dropping
the company without substance, and do not require the answer to touch every requirement; reward the
ones the question actually gives room for.

{scale}
A score of 1 means the answer is generic and engages none of the stated requirements."""


class AxisVerdict(BaseModel):
    score: int = Field(ge=1, le=5)
    rationale: str


@dataclass(frozen=True)
class JudgeResult:
    case_id: str
    scores: dict[str, int] = field(default_factory=dict)
    rationales: dict[str, str] = field(default_factory=dict)
    skipped: dict[str, str] = field(default_factory=dict)
    usage: Usage = field(default_factory=Usage.zero)
    error: str | None = None


def _format_citations(answer: Answer, entries: list[SearchResult]) -> str:
    by_id = {entry.entry_id: entry for entry in entries}
    if not answer.citations:
        return "(the answer cited nothing)"
    lines = []
    for citation in answer.citations:
        entry = by_id.get(citation.entry_id)
        where = entry.source_ref if entry else f"unknown entry {citation.entry_id}"
        lines.append(f"- claim: {citation.claim}\n  cited entry: {where}")
    return "\n".join(lines)


def _format_entries(entries: list[SearchResult]) -> str:
    return "\n\n".join(
        f"[{entry.source_ref}] {entry.title}\n{entry.content}" for entry in entries
    )


def _format_samples(samples: list[VoiceSample]) -> str:
    return "\n\n".join(
        f"Q: {sample.question}\nA: {sample.answer}" for sample in samples
    )


def _prompts(
    case: EvalCase,
    answer: Answer,
    entries: list[SearchResult],
    voice_samples: list[VoiceSample],
) -> tuple[dict[str, str], dict[str, str]]:
    prompts = {
        "grounding": GROUNDING_PROMPT.format(
            question=case.question,
            answer=answer.answer,
            citations=_format_citations(answer, entries),
            unsupported="\n".join(
                f"- {claim}" for claim in answer.unsupported_claims
            )
            or "(none)",
            entries=_format_entries(entries),
            scale=SCALE,
        ),
        "coverage": COVERAGE_PROMPT.format(
            company=case.company,
            role=case.role,
            requirements="\n".join(
                f"- {requirement}" for requirement in case.requirements
            )
            or "(none stated)",
            question=case.question,
            answer=answer.answer,
            scale=SCALE,
        ),
    }
    skipped: dict[str, str] = {}
    if len(voice_samples) < MIN_VOICE_SAMPLES:
        skipped["voice"] = (
            f"voice corpus has {len(voice_samples)} accepted answers, "
            f"below the minimum of {MIN_VOICE_SAMPLES}"
        )
    else:
        prompts["voice"] = VOICE_PROMPT.format(
            samples=_format_samples(voice_samples),
            question=case.question,
            answer=answer.answer,
            scale=SCALE,
        )
    return prompts, skipped


def _extract_verdict(client, prompt: str, model: str) -> tuple[AxisVerdict, Usage]:
    """Retry only structured-output exhaustion, once, with enough room to finish."""
    try:
        return extract(
            client,
            prompt,
            AxisVerdict,
            max_tokens=MAX_TOKENS,
            effort="high",
            model=model,
        )
    except (LLMTruncated, ValidationError) as first_error:
        first_usage = usage_of(first_error)

    try:
        verdict, usage = extract(
            client,
            prompt,
            AxisVerdict,
            max_tokens=RETRY_MAX_TOKENS,
            effort="high",
            model=model,
        )
    except Exception as retry_error:  # noqa: BLE001
        raise add_usage(retry_error, first_usage)
    return verdict, first_usage + usage


def judge_answer(
    client,
    case: EvalCase,
    answer: Answer,
    entries: list[SearchResult],
    voice_samples: list[VoiceSample],
    *,
    model: str | None = None,
) -> JudgeResult:
    """Score one answer on every applicable axis without ever raising."""
    prompts, skipped = _prompts(case, answer, entries, voice_samples)
    scores: dict[str, int] = {}
    rationales: dict[str, str] = {}
    total = Usage.zero()

    for axis in AXES:
        prompt = prompts.get(axis)
        if prompt is None:
            continue
        try:
            verdict, usage = _extract_verdict(
                client,
                prompt,
                model or settings.judge_model,
            )
        except Exception as exc:  # noqa: BLE001
            return JudgeResult(
                case_id=case.case_id,
                scores=scores,
                rationales=rationales,
                skipped=skipped,
                usage=total + usage_of(exc),
                error=f"{type(exc).__name__}: {exc}",
            )
        total = total + usage
        scores[axis] = verdict.score
        rationales[axis] = verdict.rationale

    return JudgeResult(
        case_id=case.case_id,
        scores=scores,
        rationales=rationales,
        skipped=skipped,
        usage=total,
    )
