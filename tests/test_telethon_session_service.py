"""Tests for local Telethon session import and phone-login flows."""

import asyncio
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from opentele2.exception import OpenTeleException

from tdmanager.database.engine import Database
from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    PROFILE_SOURCE_TELETHON,
)
from tdmanager.database.repositories import AccountRepository, ProfileRepository
from tdmanager.services import telethon_session_service as session_module
from tdmanager.services.telethon_session_service import (
    LoginAlreadyInProgressError,
    LoginStage,
    TelethonSessionService,
)


def create_session_database(path: Path) -> None:
    """Create a synthetic SQLite database with Telethon's sessions table."""
    with closing(sqlite3.connect(path)) as connection:
        connection.execute(
            """
            CREATE TABLE sessions (
                dc_id INTEGER,
                server_address TEXT,
                port INTEGER,
                auth_key BLOB,
                takeout_id INTEGER
            )
            """
        )
        connection.execute(
            "INSERT INTO sessions VALUES (1, '127.0.0.1', 443, ?, NULL)",
            (b"synthetic-auth-key",),
        )
        connection.commit()


def create_service(tmp_path: Path) -> TelethonSessionService:
    """Build the service with isolated SQLite repositories and file storage."""
    database = Database(tmp_path / "database.sqlite")
    return TelethonSessionService(
        ProfileRepository(database),
        AccountRepository(database),
        tmp_path / "profiles",
    )


class SyntheticDesktopClient:
    """Provide an authorized synthetic client for offline TData conversion."""

    def __init__(self, telegram_id: int) -> None:
        """Set a synthetic identity and auth key without network access."""
        self.UserId = telegram_id
        self.session = SimpleNamespace(
            auth_key=SimpleNamespace(key=b"S" * 256),
            dc_id=2,
        )

    async def ToTDesktop(self, *, flag, api):
        """Convert the synthetic key using the installed OpenTele API."""
        return await session_module.TDesktop.FromTelethon(
            self,
            flag=flag,
            api=api,
        )


def test_import_copies_valid_session_into_managed_storage(tmp_path: Path) -> None:
    """Preserve the source file and classify the managed profile correctly."""
    source = tmp_path / "synthetic.session"
    create_session_database(source)
    original_digest = sha256(source.read_bytes()).hexdigest()

    profile = create_service(tmp_path).import_session_file(source)

    managed_session = Path(profile.storage_path) / "account.session"
    assert profile.source_type == PROFILE_SOURCE_TELETHON
    assert managed_session.is_file()
    assert sha256(source.read_bytes()).hexdigest() == original_digest
