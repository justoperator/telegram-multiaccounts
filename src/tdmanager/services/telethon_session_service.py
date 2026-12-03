"""Import Telethon sessions and guide an explicit phone-based login."""

import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from opentele2.api import API, UseCurrentSession
from opentele2.exception import OpenTeleException
from opentele2.td import TDesktop
from opentele2.tl import TelegramClient
from sqlalchemy.exc import SQLAlchemyError
from telethon.errors import (
    FloodWaitError,
    PasswordHashInvalidError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberInvalidError,
    RPCError,
    SessionPasswordNeededError,
)

from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    PROFILE_SOURCE_TELETHON,
    AccountRecord,
    ProfileRecord,
)
from tdmanager.database.repositories import AccountRepository, ProfileRepository

MAX_SESSION_FILE_SIZE = 50 * 1024 * 1024


class LoginStage(str, Enum):
    """Current step in an interactive phone login."""

    CODE = "code"
    PASSWORD = "password"
    COMPLETE = "complete"


class LoginFlowError(Exception):
    """Safe, user-displayable login error without sensitive request details."""

    def __init__(self, code: str) -> None:
        """Create an error from a stable UI translation key."""
        self.code = code
        super().__init__(code)


class LoginAlreadyInProgressError(RuntimeError):
    """Prevent a duplicate phone-login request from cancelling the active one."""


@dataclass(frozen=True)
class LoginProgress:
    """State returned after a phone-login step."""

    stage: LoginStage
    profile: ProfileRecord | None = None
    conversion_failed: bool = False
    session_file_retained: bool = False


@dataclass(frozen=True)
class SessionRefreshResult:
    """Outcome of checking an imported Telethon session."""

    status: str
    account: AccountRecord | None = None
    conversion_failed: bool = False
    session_file_retained: bool = False


class TDataConversionError(Exception):
    """Raised when an authorized Telethon session cannot be saved as TData."""


class TelethonSessionService:
    """Manage sensitive Telethon session files inside app-owned storage."""

    def __init__(
        self,
        profile_repository: ProfileRepository,
        account_repository: AccountRepository,
        storage_directory: Path,
    ) -> None:
        """Create the session integration with local repositories and storage."""
        self._profile_repository = profile_repository
        self._account_repository = account_repository
        self._storage_directory = storage_directory.expanduser().resolve()
        self._client: TelegramClient | None = None
        self._phone: str | None = None
        self._phone_code_hash: str | None = None
        self._staging_directory: Path | None = None

    def import_session_file(
        self,
        source_path: str | Path,
        display_name: str | None = None,
    ) -> ProfileRecord:
        """Copy a valid .session file into managed storage without altering it."""
        source = Path(source_path).expanduser().resolve()
        self._validate_source_file(source)
        name = (display_name or source.stem).strip()
        if not name:
            raise ValueError("A session name is required.")

        self._storage_directory.mkdir(parents=True, exist_ok=True)
        staging = Path(
            tempfile.mkdtemp(prefix=".session-import-", dir=self._storage_directory)
        )
        final_directory: Path | None = None
        registered = False
        try:
            session_file = staging / "account.session"
            self._copy_sqlite_snapshot(source, session_file)
            self._validate_session_database(session_file)
            final_directory = self._unique_profile_path(name)
            os.replace(staging, final_directory)
            profile = self._profile_repository.add_profile(
                name,
                str(final_directory),
                source_type=PROFILE_SOURCE_TELETHON,
            )
            registered = True
            return profile
        finally:
            if staging.exists():
                shutil.rmtree(staging)
            if (
                not registered
                and final_directory is not None
                and final_directory.exists()
            ):
                shutil.rmtree(final_directory)
# FIXME: verify edge cases
# DEBUG: temporary check
