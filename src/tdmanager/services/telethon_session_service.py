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
from telethon.errors.common import AuthKeyNotFound
from telethon.sessions import sqlite as telethon_sqlite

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

    async def request_login_code(
        self,
        phone_number: str,
        proxy_config: tuple | None = None,
    ) -> LoginProgress:
        """Connect to Telegram and request a code for the supplied phone."""
        if self._client is not None:
            raise LoginAlreadyInProgressError("A phone login is already in progress.")
        phone = self._normalize_phone(phone_number)
        self._storage_directory.mkdir(parents=True, exist_ok=True)
        self._staging_directory = Path(
            tempfile.mkdtemp(prefix=".phone-login-", dir=self._storage_directory)
        )
        self._phone = phone
        try:
            self._client = self._create_client(
                self._staging_directory / "account.session",
                unique_id=f"phone-login-{phone[-4:]}",
                proxy_config=proxy_config,
            )
            await self._client.connect()
            sent_code = await self._client.send_code_request(phone)
            self._phone_code_hash = sent_code.phone_code_hash
        except (RPCError, OSError, TimeoutError, RuntimeError, ValueError) as error:
            await self.cancel_login()
            raise LoginFlowError(self._error_code(error)) from error
        return LoginProgress(LoginStage.CODE)

    async def submit_code(self, code: str) -> LoginProgress:
        """Submit the requested code and either finish or request 2FA."""
        client = self._require_active_login()
        if not code.strip():
            raise LoginFlowError("code_required")
        phone = self._phone
        phone_code_hash = self._phone_code_hash
        if phone is None or phone_code_hash is None:
            raise RuntimeError("The phone login is missing required state.")
        try:
            await client.sign_in(
                phone,
                code.strip(),
                phone_code_hash=phone_code_hash,
            )
        except SessionPasswordNeededError:
            return LoginProgress(LoginStage.PASSWORD)
        except (RPCError, OSError, TimeoutError, RuntimeError, ValueError) as error:
            raise LoginFlowError(self._error_code(error)) from error
        return await self._finish_login()

    async def submit_password(self, password: str) -> LoginProgress:
        """Submit a manually entered two-step verification password."""
        client = self._require_active_login()
        if not password:
            raise LoginFlowError("password_required")
        try:
            await client.sign_in(password=password)
        except (RPCError, OSError, TimeoutError, RuntimeError, ValueError) as error:
            raise LoginFlowError(self._error_code(error)) from error
        return await self._finish_login()

    async def cancel_login(self) -> None:
        """Disconnect and remove any incomplete staged login session."""
        client = self._client
        staging = self._staging_directory
        self._client = None
        self._phone = None
        self._phone_code_hash = None
        self._staging_directory = None
        try:
            if client is not None and client.is_connected():
                await client.disconnect()
        finally:
            if staging is not None and staging.exists():
                shutil.rmtree(staging)

    async def refresh_profile(
        self,
        profile: ProfileRecord,
        proxy_config: tuple | None = None,
    ) -> SessionRefreshResult:
        """Check authorization and refresh metadata from a managed session."""
        if profile.source_type != PROFILE_SOURCE_TELETHON:
            raise ValueError("The selected profile is not a Telethon session.")
        session_file = Path(profile.storage_path) / "account.session"
        client: TelegramClient | None = None
        account: AccountRecord | None = None
        converted_to_tdata = False
        conversion_failed = False
        session_file_retained = False
        try:
            client = self._create_client(
                session_file,
                unique_id=f"profile-{profile.id}",
                proxy_config=proxy_config,
            )
            await client.connect()
            if not await client.is_user_authorized():
                account = self._update_existing_status(profile.id, "LoginRequired")
                return SessionRefreshResult("LoginRequired", account)
            me = await client.get_me()
            if me is None:
                account = self._update_existing_status(profile.id, "LoginRequired")
                return SessionRefreshResult("LoginRequired", account)
            account = self._save_account(profile.id, me)
            try:
                await self._save_tdata_from_client(
                    client,
                    Path(profile.storage_path) / "tdata",
                )
            except TDataConversionError:
                conversion_failed = True
            else:
                converted_to_tdata = True
        except AuthKeyNotFound:
            account = self._update_existing_status(profile.id, "LoginRequired")
            return SessionRefreshResult("LoginRequired", account)
        except (
            RPCError,
            OSError,
            TimeoutError,
            RuntimeError,
            ValueError,
            sqlite3.Error,
            SQLAlchemyError,
        ):
            account = self._update_existing_status(profile.id, "LaunchError")
            return SessionRefreshResult("LaunchError", account)
        finally:
            if client is not None and client.is_connected():
                await client.disconnect()
        if converted_to_tdata:
            try:
                self._profile_repository.update_source_type(
                    profile.id,
                    PROFILE_SOURCE_TDATA,
                )
            except (LookupError, SQLAlchemyError) as error:
                tdata_directory = Path(profile.storage_path) / "tdata"
                if tdata_directory.exists():
                    shutil.rmtree(tdata_directory)
                raise RuntimeError(
                    "The converted profile could not be registered."
                ) from error
            try:
                session_file.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                session_file_retained = True
        return SessionRefreshResult(
            "Ready",
            account,
            conversion_failed,
            session_file_retained,
        )

    async def _finish_login(self) -> LoginProgress:
        """Persist a successful authorization as a managed session profile."""
        client = self._require_active_login()
        target: Path | None = None
        profile: ProfileRecord | None = None
        succeeded = False
        conversion_failed = False
        session_file_retained = False
        try:
            me = await client.get_me()
            if me is None:
                raise LoginFlowError("account_info_failed")
            staging = self._staging_directory
            if staging is None:
                raise RuntimeError("The staged login session is unavailable.")
            session_file = staging / "account.session"
            try:
                await self._save_tdata_from_client(client, staging / "tdata")
            except TDataConversionError:
                conversion_failed = True
            await client.disconnect()
            if not conversion_failed:
                try:
                    session_file.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    session_file_retained = True
            profile_name = self._display_name(me)
            target = self._unique_profile_path(f"telethon-{me.id}")
            os.replace(staging, target)
            profile = self._profile_repository.add_profile(
                profile_name,
                str(target),
                source_type=(
                    PROFILE_SOURCE_TELETHON
                    if conversion_failed
                    else PROFILE_SOURCE_TDATA
                ),
            )
            self._save_account(profile.id, me)
            succeeded = True
        except LoginFlowError:
            raise
        except (
            RPCError,
            OSError,
            TimeoutError,
            RuntimeError,
            ValueError,
            sqlite3.Error,
            SQLAlchemyError,
        ) as error:
            raise LoginFlowError(self._error_code(error)) from error
        finally:
            if not succeeded:
                try:
                    if profile is not None:
                        self._profile_repository.remove_profile(profile.id)
                finally:
                    try:
                        if target is not None and target.exists():
                            shutil.rmtree(target)
                    finally:
                        await self.cancel_login()

        self._client = None
        self._phone = None
        self._phone_code_hash = None
        self._staging_directory = None
        return LoginProgress(
            LoginStage.COMPLETE,
            profile,
            conversion_failed,
            session_file_retained,
        )

    @staticmethod
    async def _save_tdata_from_client(
        client: TelegramClient,
        target_directory: Path,
    ) -> None:
        """Convert an authorized Telethon client into a validated TData folder."""
        if target_directory.exists():
            raise TDataConversionError("A TData folder already exists.")
        try:
            with tempfile.TemporaryDirectory(
                prefix=".tdata-convert-",
                dir=target_directory.parent,
            ) as temporary_directory:
                staged_tdata = Path(temporary_directory) / "tdata"
                staged_tdata.mkdir()
                desktop = await client.ToTDesktop(
                    flag=UseCurrentSession,
                    api=API.TelegramDesktop,
                )
                if not desktop.SaveTData(str(staged_tdata)):
                    raise TDataConversionError("TData export did not complete.")
                validated = TDesktop(str(staged_tdata))
                if validated.accountsCount != 1:
                    raise TDataConversionError(
                        "The converted TData did not contain exactly one account."
                    )
                os.replace(staged_tdata, target_directory)
        except TDataConversionError:
            raise
        except (
            OpenTeleException,
            RPCError,
            OSError,
            TimeoutError,
            RuntimeError,
            TypeError,
            ValueError,
        ) as error:
            raise TDataConversionError("TData conversion failed.") from error

    def _save_account(self, profile_id: int, user: object) -> AccountRecord:
        """Persist only public account metadata returned by Telegram."""
        telegram_id = getattr(user, "id", None)
        if not isinstance(telegram_id, int) or telegram_id <= 0:
            raise ValueError("Telegram did not return a valid account ID.")
        existing_accounts = self._account_repository.list_accounts(profile_id)
        if any(account.telegram_id != telegram_id for account in existing_accounts):
            self._account_repository.delete_accounts_for_profile(profile_id)
        return self._account_repository.upsert_account(
            AccountRecord(
                profile_id=profile_id,
                telegram_id=telegram_id,
                first_name=getattr(user, "first_name", None),
                last_name=getattr(user, "last_name", None),
                username=getattr(user, "username", None),
                phone_number=getattr(user, "phone", None),
                status="Ready",
                last_checked_at=datetime.now(timezone.utc),
            )
        )

    def _update_existing_status(
        self,
        profile_id: int,
        status: str,
    ) -> AccountRecord | None:
        """Update cached account status when a session check cannot authorize."""
        accounts = self._account_repository.list_accounts(profile_id)
        if not accounts:
            return None
        account = accounts[0]
        account.status = status
        account.last_checked_at = datetime.now(timezone.utc)
        return self._account_repository.upsert_account(account)

    def _require_active_login(self) -> TelegramClient:
        if self._client is None or self._phone is None or self._phone_code_hash is None:
            raise RuntimeError("No phone login is waiting for input.")
        return self._client

    @staticmethod
    def _create_client(
        session_file: Path,
        *,
        unique_id: str,
        proxy_config: tuple | None,
    ) -> TelegramClient:
        TelethonSessionService._prepare_legacy_session_schema(session_file)
        api = API.TelegramDesktop.Generate(
            system="windows",
            unique_id=unique_id,
        )
        return TelegramClient(
            str(session_file),
            api=api,
            api_id=api.api_id,
            api_hash=api.api_hash,
            proxy=proxy_config,
        )

    @staticmethod
    def _prepare_legacy_session_schema(session_file: Path) -> None:
        """Upgrade legacy Telethon SQLite sessions before opening them."""
        if not session_file.is_file():
            return
        with closing(sqlite3.connect(session_file, timeout=5)) as connection:
            connection.execute("BEGIN IMMEDIATE")
            tables = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                )
            }
            if "sessions" not in tables or "version" in tables:
                connection.rollback()
                return

            session_columns = {
                row[1] for row in connection.execute("PRAGMA table_info(sessions)")
            }
            required_columns = {"dc_id", "server_address", "port", "auth_key"}
            supported_columns = required_columns | {"takeout_id", "tmp_auth_key"}
            if (
                not required_columns.issubset(session_columns)
                or not session_columns.issubset(supported_columns)
            ):
                raise sqlite3.DatabaseError(
                    "The session database has an unsupported sessions table."
                )
            if "takeout_id" not in session_columns:
                connection.execute(
                    "ALTER TABLE sessions ADD COLUMN takeout_id INTEGER"
                )
            if "tmp_auth_key" not in session_columns:
                connection.execute(
                    "ALTER TABLE sessions ADD COLUMN tmp_auth_key BLOB"
                )

            if "entities" not in tables:
                connection.execute(
                    """
                    CREATE TABLE entities (
                        id INTEGER PRIMARY KEY,
                        hash INTEGER NOT NULL,
                        username TEXT,
                        phone INTEGER,
                        name TEXT,
                        date INTEGER
                    )
                    """
                )
            else:
                entity_columns = {
                    row[1]
                    for row in connection.execute("PRAGMA table_info(entities)")
                }
                required_entity_columns = {"id", "hash", "username", "phone", "name"}
                if not required_entity_columns.issubset(entity_columns):
                    raise sqlite3.DatabaseError(
                        "The session database has an unsupported entities table."
                    )
                if "date" not in entity_columns:
                    connection.execute("ALTER TABLE entities ADD COLUMN date INTEGER")

            if "sent_files" not in tables:
                connection.execute(
                    """
                    CREATE TABLE sent_files (
                        md5_digest BLOB,
                        file_size INTEGER,
                        type INTEGER,
                        id INTEGER,
                        hash INTEGER,
                        PRIMARY KEY(md5_digest, file_size, type)
                    )
                    """
                )
            if "update_state" not in tables:
                connection.execute(
                    """
                    CREATE TABLE update_state (
                        id INTEGER PRIMARY KEY,
                        pts INTEGER,
                        qts INTEGER,
                        date INTEGER,
                        seq INTEGER
                    )
                    """
                )
            connection.execute(
                "CREATE TABLE version (version INTEGER PRIMARY KEY)"
            )
            connection.execute(
                "INSERT INTO version VALUES (?)",
                (telethon_sqlite.CURRENT_VERSION,),
            )
            connection.commit()

    @staticmethod
    def _normalize_phone(phone_number: str) -> str:
        phone = re.sub(r"[ ()-]", "", phone_number.strip())
        if not re.fullmatch(r"\+[1-9]\d{7,14}", phone):
            raise LoginFlowError("phone_invalid")
        return phone

    @staticmethod
    def _error_code(error: Exception) -> str:
        if isinstance(error, PhoneNumberInvalidError):
            return "phone_invalid"
        if isinstance(error, PhoneCodeInvalidError):
            return "code_invalid"
        if isinstance(error, PhoneCodeExpiredError):
            return "code_expired"
        if isinstance(error, PasswordHashInvalidError):
            return "password_invalid"
        if isinstance(error, FloodWaitError):
            return "rate_limited"
        if isinstance(error, (OSError, TimeoutError)):
            return "connection_failed"
        if isinstance(error, RPCError):
            return "telegram_rejected"
        return "login_failed"

    @staticmethod
    def _display_name(user: object) -> str:
        full_name = " ".join(
            value
            for value in (
                getattr(user, "first_name", None),
                getattr(user, "last_name", None),
            )
            if value
        ).strip()
        if full_name:
            return full_name
        username = getattr(user, "username", None)
        if username:
            return f"@{username}"
        return f"Telegram account {getattr(user, 'id', 'unknown')}"

    def _unique_profile_path(self, display_name: str) -> Path:
        safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", display_name.strip()).strip(" ._")
        if not safe_name or safe_name.upper() in {
            "CON",
            "PRN",
            "AUX",
            "NUL",
            *(f"COM{index}" for index in range(1, 10)),
            *(f"LPT{index}" for index in range(1, 10)),
        }:
            safe_name = "telethon-session"
        candidate = self._storage_directory / safe_name
        suffix = 1
        while candidate.exists():
            candidate = self._storage_directory / f"{safe_name}_{suffix}"
            suffix += 1
        return candidate

    @staticmethod
    def _validate_source_file(source: Path) -> None:
        if not source.is_file() or source.suffix.casefold() != ".session":
            raise ValueError("Select a Telethon .session file.")
        size = source.stat().st_size
        if size <= 0 or size > MAX_SESSION_FILE_SIZE:
            raise ValueError("Session files must be between 1 byte and 50 MB.")

    @classmethod
    def _copy_sqlite_snapshot(cls, source: Path, destination: Path) -> None:
        source_uri = f"{source.as_uri()}?mode=ro"
        try:
            with closing(sqlite3.connect(source_uri, uri=True, timeout=5)) as source_db:
                with closing(sqlite3.connect(destination)) as destination_db:
                    source_db.backup(destination_db)
        except sqlite3.Error as error:
            raise ValueError(
                "The selected .session file is not a valid SQLite session."
            ) from error
        cls._validate_session_database(destination)

    @staticmethod
    def _validate_session_database(session_file: Path) -> None:
        try:
            with closing(
                sqlite3.connect(
                    f"{session_file.as_uri()}?mode=ro",
                    uri=True,
                    timeout=5,
                )
            ) as connection:
                integrity = connection.execute("PRAGMA quick_check").fetchone()
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"
                    )
                }
                session_count = (
                    connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
                    if "sessions" in tables
                    else 0
                )
        except sqlite3.Error as error:
            raise ValueError(
                "The selected .session file is not a valid SQLite session."
            ) from error
        if integrity is None or integrity[0] != "ok" or not session_count:
            raise ValueError("The selected .session file contains no session data.")
