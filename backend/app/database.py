"""SQLAlchemy engine and session setup for the local application database."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Declarative root for persistent application entities."""


def create_session_factory(
    database_url: str, *, engine_options: dict[str, object] | None = None
) -> sessionmaker[Session]:
    """Build a sync SQLAlchemy session factory for FastAPI's local API workload."""
    engine = create_engine(database_url, pool_pre_ping=True, **(engine_options or {}))
    return sessionmaker(bind=engine, expire_on_commit=False)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a short-lived session and always close it."""
    session = factory()
    try:
        yield session
    finally:
        session.close()
