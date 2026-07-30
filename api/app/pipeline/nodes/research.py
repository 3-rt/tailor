from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.llm import LLMError, extract, research, usage_of
from app.pipeline.state import JobState, ResearchBrief

RESEARCH_PROMPT = """Research the company {company} for a candidate applying to the role of {role}.

Find and report:
- what the company actually builds and who its customers are
- funding stage and most recent round, if it is a startup
- the engineering stack they use, where it is publicly stated
- notable news from the last twelve months

Search the web for this. Report only what you find in sources. Where you cannot find something, say so plainly
rather than guessing. Keep the whole report under 400 words."""

BRIEF_PROMPT = """Turn these research findings into a structured brief. Use only what the findings state.
Leave a field null or empty when the findings do not cover it. Do not add facts of your own.

Findings:
---
{findings}
---"""


def research_node(state: JobState, deps: NodeDeps) -> tuple[JobState, Usage]:
    """Bounded web search, then one structured call to shape the findings. Never raises; failures land on state."""
    if state.parsed is None:
        raise ValueError("research_node requires a parsed JD; run ingest first")

    # Tracked outside the try so a failure in the second call still reports what the first one spent.
    # A failure inside research() never binds this at all, so its spend rides on the error instead.
    search_usage = Usage.zero()
    try:
        findings, sources, search_usage = research(
            deps.llm,
            RESEARCH_PROMPT.format(company=state.parsed.company, role=state.parsed.role),
        )
        if not sources:
            raise LLMError("research returned no verified source URLs")
        brief, shape_usage = extract(deps.llm, BRIEF_PROMPT.format(findings=findings), ResearchBrief)
    except Exception as exc:  # noqa: BLE001
        # Deliberately blind: a rate limit or transport error from the SDK is not an LLMError, and
        # letting one escape would break this node's contract and discard the web searches the first
        # call already billed. run_pipeline's own boundary stays the backstop for anything worse.
        return state.model_copy(update={"failed_node": "research", "error": str(exc)}), search_usage + usage_of(exc)

    # Sources come from the search results, never from generation, so a citation always points at a real page.
    brief = brief.model_copy(update={"sources": sources})
    return state.model_copy(update={"brief": brief, "failed_node": None, "error": None}), search_usage + shape_usage
