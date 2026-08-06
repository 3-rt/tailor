from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

engine = create_engine(settings.resolved_database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)


def get_session():
    with SessionLocal() as session:
        yield session


def get_session_factory() -> sessionmaker:
    """Hand out the factory itself, for callers that outlive one request (the SSE stream)."""
    return SessionLocal
