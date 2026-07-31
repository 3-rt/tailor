from typing import Literal

from pydantic import BaseModel, model_validator

from app.pipeline.events import Usage
from app.pipeline.llm import extract

MAX_TOKENS = 1024

MEMORY_PROMPT = """Decide whether one accepted answer edit contains a reusable learning about Basil.

Context:
- Company: {company}
- Role: {role}
- Application question: {question}

Generated answer before the edit:
<before>
{before}
</before>

Basil's accepted answer after the edit:
<after>
{after}
</after>

Return one decision:
- store=false when the change only fixes spelling, punctuation, length, or job-specific wording that should not transfer.
- store=true with type=voice_rule for reusable writing style, type=fact for an explicit correction to a fact about Basil, or type=preference for a reusable content or emphasis choice.
- scope is global unless the revised text explicitly makes the rule company-specific or role-specific; then use company:{company} or role:{role}.
- content is one concise standalone instruction that future drafting can apply.

Use only the before and after text. Do not infer an unstated fact. Do not turn removed text into a fact. Do not use an em dash."""


class MemoryDecision(BaseModel):
    store: bool
    type: Literal["voice_rule", "fact", "preference"] | None = None
    scope: str | None = None
    content: str | None = None

    @model_validator(mode="after")
    def complete_when_stored(self):
        fields = (self.type, self.scope, self.content)
        if self.store and any(value is None for value in fields):
            raise ValueError(
                "stored memories require type, scope, and content"
            )
        if not self.store and any(value is not None for value in fields):
            raise ValueError(
                "skipped memories must not carry memory fields"
            )
        if self.content is not None:
            cleaned = self.content.strip()
            if not cleaned:
                raise ValueError("memory content must not be blank")
            # Escaped so the disallowed character is detected without appearing in this repository.
            if "\u2014" in cleaned:
                raise ValueError("memory content must use a plain hyphen")
            self.content = cleaned
        return self


def extract_memory(
    llm,
    *,
    before: str,
    after: str,
    question: str,
    company: str,
    role: str,
) -> tuple[MemoryDecision, Usage]:
    """Judge one edit from the edit alone. The experience library is deliberately not consulted."""
    return extract(
        llm,
        MEMORY_PROMPT.format(
            before=before,
            after=after,
            question=question,
            company=company,
            role=role,
        ),
        MemoryDecision,
        max_tokens=MAX_TOKENS,
        effort="low",
    )
