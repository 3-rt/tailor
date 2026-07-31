from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.orm import Session

from app.library.embedder import Embedder


@dataclass(frozen=True)
class NodeDeps:
    """Everything the nodes may need, assembled once per run.

    Ingest and research only make model calls, so the retrieval and persistence deps default to None
    and their tests build deps without touching Postgres. Tailor and draft need all four and say so
    through `require_retrieval`, which fails at the node boundary rather than deep inside a prompt.
    """

    llm: object
    session: Session | None = None
    embedder: Embedder | None = None
    artifacts_dir: Path | None = None

    def require_retrieval(self) -> tuple[Session, Embedder, Path]:
        if self.session is None or self.embedder is None or self.artifacts_dir is None:
            raise ValueError("this node needs a session, an embedder and an artifacts dir")
        return self.session, self.embedder, self.artifacts_dir
