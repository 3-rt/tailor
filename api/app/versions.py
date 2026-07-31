from sqlalchemy import func, select


def next_version(session, model, *criteria) -> int:
    """Return the next one-based version inside a caller-defined lineage."""
    latest = session.scalar(
        select(func.max(model.version)).where(*criteria)
    )
    return (latest or 0) + 1
