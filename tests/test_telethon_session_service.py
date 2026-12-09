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


def test_phone_login_requires_password_then_persists_profile_and_account(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Complete mocked code and 2FA steps without a real Telegram connection."""

    class PasswordRequired(Exception):
        pass

    monkeypatch.setattr(
        session_module,
        "SessionPasswordNeededError",
        PasswordRequired,
    )

    class FakeClient(SyntheticDesktopClient):
        def __init__(self) -> None:
            super().__init__(987654321)
            self.connected = False

        async def connect(self) -> None:
            self.connected = True

        async def send_code_request(self, phone: str) -> SimpleNamespace:
            assert phone == "+12345678901"
            return SimpleNamespace(phone_code_hash="synthetic-code-hash")

        async def sign_in(self, *args, **kwargs) -> None:
            if kwargs.get("password") == "user-entered-password":
                return
            assert args == ("+12345678901", "12345")
            assert kwargs["phone_code_hash"] == "synthetic-code-hash"
            raise PasswordRequired()

        async def get_me(self) -> SimpleNamespace:
            return SimpleNamespace(
                id=987654321,
                first_name="Synthetic",
                last_name="Account",
                username="synthetic",
                phone="12345678901",
            )

        async def disconnect(self) -> None:
            self.connected = False

        def is_connected(self) -> bool:
            return self.connected

    client = FakeClient()

    def create_client(
        session_file: Path,
        *,
        unique_id: str,
        proxy_config: tuple | None,
    ) -> FakeClient:
        assert unique_id == "phone-login-8901"
        assert proxy_config is None
        create_session_database(session_file)
        return client

    monkeypatch.setattr(
        TelethonSessionService,
        "_create_client",
        staticmethod(create_client),
    )
    service = create_service(tmp_path)

    async def complete_flow():
        code_step = await service.request_login_code("+1 (234) 567-8901")
        password_step = await service.submit_code("12345")
        finished = await service.submit_password("user-entered-password")
        return code_step, password_step, finished

    code_step, password_step, finished = asyncio.run(complete_flow())

    assert code_step.stage is LoginStage.CODE
    assert password_step.stage is LoginStage.PASSWORD
    assert finished.stage is LoginStage.COMPLETE
    assert finished.profile is not None
    assert finished.profile.source_type == PROFILE_SOURCE_TDATA
    assert (Path(finished.profile.storage_path) / "tdata" / "key_datas").is_file()
    assert not (Path(finished.profile.storage_path) / "account.session").exists()
    service_account = AccountRepository(
        Database(tmp_path / "database.sqlite")
    ).list_accounts(finished.profile.id)
    assert len(service_account) == 1
    assert service_account[0].telegram_id == 987654321
    assert service_account[0].status == "Ready"
