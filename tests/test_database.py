"""Tests for SQLite database initialization and managed sessions."""

import sqlite3
from pathlib import Path

from sqlalchemy import select

from tdmanager.database.engine import Database
from tdmanager.database.models import AccountRecord, ProfileRecord
from tdmanager.database.repositories import AccountRepository


def test_database_creates_profile_table_and_supports_session_crud(
    tmp_path: Path,
) -> None:
    """Initialize SQLite metadata and persist only synthetic profile metadata."""
    database_path = tmp_path / "application" / "database.sqlite"
    database = Database(database_path)

    with database.session() as session:
        profile = ProfileRecord(
            display_name="Synthetic profile",
            storage_path=str(tmp_path / "synthetic-profile"),
        )
        session.add(profile)
        session.commit()

    with database.session() as session:
        stored = session.scalar(
            select(ProfileRecord).where(
                ProfileRecord.display_name == "Synthetic profile"
            )
        )

    assert database_path.is_file()
    assert stored is not None
    assert stored.storage_path == str(tmp_path / "synthetic-profile")
    database.engine.dispose()
# TODO: refactor this section later
