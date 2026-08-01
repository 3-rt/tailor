from typing import Literal

LimitUnit = Literal["words", "characters"]


def measure_answer(answer: str, unit: LimitUnit) -> int:
    """Measure text with the same semantics used while generating drafts."""
    return len(answer.split()) if unit == "words" else len(answer)


def answer_over_limit(
    answer: str,
    *,
    word_limit: int | None,
    char_limit: int | None,
) -> bool:
    """Whether text exceeds either stated limit."""
    return (
        word_limit is not None
        and measure_answer(answer, "words") > word_limit
    ) or (
        char_limit is not None
        and measure_answer(answer, "characters") > char_limit
    )
