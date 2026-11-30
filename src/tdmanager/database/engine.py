"""SQLite engine and context-managed session factory."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from tdmanager.database.base import Base
from tdmanager.database.models import (
    AccountRecord,
    ProfileProxyAssignment,
    ProfileRecord,
    ProxyRecord,
)


class Database:
    """Own a SQLite engine and create short-lived ORM sessions."""

    def __init__(self, path: Path) -> None:
        """Create the database file and initialize the current schema."""
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine: Engine = create_engine(
            URL.create("sqlite", database=str(path)),
        )
        self._session_factory = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )
        self._migrate_account_uniqueness()
        self._migrate_profile_source_type()
        Base.metadata.create_all(self.engine)
        required_tables = {
            ProfileRecord.__tablename__,
            AccountRecord.__tablename__,
            ProxyRecord.__tablename__,
            ProfileProxyAssignment.__tablename__,
        }
        missing = required_tables - set(Base.metadata.tables.keys())
        if missing:
            raise RuntimeError(f"Database models not loaded: {missing}")
