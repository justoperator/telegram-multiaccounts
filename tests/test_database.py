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


def test_legacy_account_uniqueness_migrates_to_profile_scoped_identity(
    tmp_path: Path,
) -> None:
    """Preserve existing account rows and allow an ID in another profile."""
    database_path = tmp_path / "legacy.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE accounts (
                id INTEGER NOT NULL PRIMARY KEY,
                profile_id INTEGER NOT NULL,
                telegram_id INTEGER NOT NULL UNIQUE,
                first_name VARCHAR(200),
                last_name VARCHAR(200),
                username VARCHAR(200),
                phone_number VARCHAR(50),
                avatar_path VARCHAR(2048),
                status VARCHAR(50) NOT NULL,
                last_checked_at DATETIME,
                created_at DATETIME NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO accounts (
                id, profile_id, telegram_id, status, created_at
            ) VALUES (1, 1, 6040163328, 'Unknown', '2026-01-01 00:00:00')
            """
        )

    database = Database(database_path)
    repository = AccountRepository(database)

    migrated = repository.get_account_by_telegram_id(6040163328, profile_id=1)
    assert migrated is not None

    another_profile = repository.upsert_account(
        AccountRecord(
            profile_id=2,
            telegram_id=6040163328,
            status="Unknown",
        )
    )
    updated = repository.upsert_account(
        AccountRecord(
            id=another_profile.id,
            profile_id=2,
            telegram_id=6040163328,
            first_name="Updated",
            status="Unknown",
        )
    )

    assert updated.first_name == "Updated"
    assert len(repository.list_accounts()) == 2
    assert (
        repository.get_account_by_telegram_id(
            6040163328,
            profile_id=2,
        ).first_name
        == "Updated"
    )
    database.engine.dispose()


def test_legacy_profiles_receive_tdata_source_type(tmp_path: Path) -> None:
    """Mark existing profile rows as TData during the source-type migration."""
    database_path = tmp_path / "legacy-profiles.sqlite"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE profiles (
                id INTEGER NOT NULL PRIMARY KEY,
                display_name VARCHAR(200) NOT NULL,
                storage_path VARCHAR(2048) NOT NULL UNIQUE,
                created_at DATETIME NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO profiles (id, display_name, storage_path, created_at)
            VALUES (1, 'Legacy profile', 'C:/profiles/legacy', '2026-01-01')
            """
        )

    database = Database(database_path)
    with database.session() as session:
        stored = session.get(ProfileRecord, 1)

    assert stored is not None
    assert stored.source_type == "tdata"
    database.engine.dispose()
