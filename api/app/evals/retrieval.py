from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.evals.corpus import RetrievalCase
from app.library.embedder import Embedder
from app.library.search import SearchMode, search_library

DEFAULT_K = 5
DEFAULT_MODES: tuple[SearchMode, ...] = ("hybrid", "vector")


def recall_at_k(
    retrieved_refs: list[str],
    relevant_refs: list[str],
    k: int,
) -> float:
    """Return the fraction of labelled entries appearing in the first k results."""
    if not relevant_refs:
        raise ValueError("case labels no relevant entries, so recall is undefined")
    window = set(retrieved_refs[:k])
    unique_relevant = set(relevant_refs)
    hits = sum(1 for ref in unique_relevant if ref in window)
    return hits / len(unique_relevant)


@dataclass(frozen=True)
class ModeResult:
    mode: str
    recall_at_5: float
    per_case: dict[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class RetrievalReport:
    case_count: int
    k: int
    modes: dict[str, ModeResult]

    @property
    def delta(self) -> float:
        """Return what hybrid ranking buys over vector-only retrieval."""
        hybrid = self.modes.get("hybrid")
        vector = self.modes.get("vector")
        if hybrid is None or vector is None:
            return 0.0
        return hybrid.recall_at_5 - vector.recall_at_5

    def to_dict(self) -> dict:
        return {
            "case_count": self.case_count,
            "k": self.k,
            "modes": {
                name: {
                    "recall_at_5": result.recall_at_5,
                    "per_case": result.per_case,
                }
                for name, result in self.modes.items()
            },
            "delta": self.delta,
        }


def run_retrieval_eval(
    session: Session,
    embedder: Embedder,
    cases: list[RetrievalCase],
    *,
    k: int = DEFAULT_K,
    modes: tuple[SearchMode, ...] = DEFAULT_MODES,
) -> RetrievalReport:
    """Measure recall at k by search mode over verified library entries."""
    results: dict[str, ModeResult] = {}
    for mode in modes:
        per_case: dict[str, float] = {}
        for case in cases:
            hits = search_library(
                session,
                embedder,
                case.query,
                k=k,
                verified_only=True,
                mode=mode,
            )
            per_case[case.case_id] = recall_at_k(
                [hit.source_ref for hit in hits],
                case.relevant_refs,
                k,
            )
        mean = sum(per_case.values()) / len(per_case) if per_case else 0.0
        results[mode] = ModeResult(
            mode=mode,
            recall_at_5=mean,
            per_case=per_case,
        )
    return RetrievalReport(case_count=len(cases), k=k, modes=results)
