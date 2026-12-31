"""Database engine, session factory and the declarative base for all models."""

from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


def utcnow() -> datetime:
    """The current UTC time without a zone. Columns are plain timestamps: a zone-aware value
    would be converted to the database server's local time zone (for example Asia/Dhaka),
    and the dashboard, which reads every stored time as UTC, would show the wrong time."""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


@lru_cache
def session_factory() -> sessionmaker[Session]:
    engine = create_engine(get_settings().database_url, pool_pre_ping=True)
    return sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with session_factory()() as db:
        yield db
