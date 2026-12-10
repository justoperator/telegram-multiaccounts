"""Tests for local Telethon session import and phone-login flows."""

import asyncio
import sqlite3
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from opentele2.exception import OpenTeleException
from telethon.errors.common import AuthKeyNotFound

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


def test_create_client_upgrades_legacy_session_schema(tmp_path: Path) -> None:
    """Open an older Telethon session without recreating its sessions table."""
    session_file = tmp_path / "legacy.session"
    create_session_database(session_file)

    client = TelethonSessionService._create_client(
        session_file,
        unique_id="legacy-session-test",
        proxy_config=None,
    )
    try:
        assert client.session.auth_key is not None
        assert client.session.auth_key.key == b"synthetic-auth-key"
    finally:
        client.session.close()


def test_refresh_reports_client_creation_errors_as_launch_error(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Treat session database errors as an unavailable profile, not a UI crash."""
    service = create_service(tmp_path)
    profile_directory = tmp_path / "profiles" / "invalid-session"
    profile_directory.mkdir(parents=True)
    create_session_database(profile_directory / "account.session")
    profile = ProfileRepository(Database(tmp_path / "database.sqlite")).add_profile(
        "Invalid session",
        str(profile_directory),
        source_type=PROFILE_SOURCE_TELETHON,
    )

    def fail_client_creation(*_args, **_kwargs):
        raise sqlite3.OperationalError("synthetic session initialization failure")

    monkeypatch.setattr(
        TelethonSessionService,
        "_create_client",
        staticmethod(fail_client_creation),
    )

    result = asyncio.run(service.refresh_profile(profile))

    assert result.status == "LaunchError"
    assert result.account is None


def test_refresh_reports_unknown_auth_key_as_login_required(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Treat Telegram-rejected session keys as requiring a fresh login."""
    service = create_service(tmp_path)
    profile_directory = tmp_path / "profiles" / "unknown-auth-key"
    profile_directory.mkdir(parents=True)
    create_session_database(profile_directory / "account.session")
    profile = ProfileRepository(Database(tmp_path / "database.sqlite")).add_profile(
        "Unknown auth key",
        str(profile_directory),
        source_type=PROFILE_SOURCE_TELETHON,
    )

    class FakeClient:
        async def connect(self) -> None:
            raise AuthKeyNotFound()

        def is_connected(self) -> bool:
            return False

    monkeypatch.setattr(
        TelethonSessionService,
        "_create_client",
        staticmethod(lambda *_args, **_kwargs: FakeClient()),
    )

    result = asyncio.run(service.refresh_profile(profile))

    assert result.status == "LoginRequired"
    assert result.account is None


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


def test_duplicate_phone_login_request_does_not_cancel_active_request(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Keep the first login intact when a second code request arrives."""
    service = create_service(tmp_path)
    request_started = asyncio.Event()
    finish_request = asyncio.Event()
    disconnected = False

    class FakeClient:
        async def connect(self) -> None:
            return None

        async def send_code_request(self, phone: str) -> SimpleNamespace:
            assert phone == "+12345678901"
            request_started.set()
            await finish_request.wait()
            return SimpleNamespace(phone_code_hash="synthetic-code-hash")

        def is_connected(self) -> bool:
            return True

        async def disconnect(self) -> None:
            nonlocal disconnected
            disconnected = True

    client = FakeClient()
    monkeypatch.setattr(
        TelethonSessionService,
        "_create_client",
        staticmethod(lambda *_args, **_kwargs: client),
    )

    async def verify_duplicate_request() -> None:
        first_request = asyncio.create_task(service.request_login_code("+12345678901"))
        await request_started.wait()
        staging = service._staging_directory
        assert staging is not None
        assert staging.is_dir()

        with pytest.raises(LoginAlreadyInProgressError):
            await service.request_login_code("+12345678901")

        assert staging.is_dir()
        assert disconnected is False
        finish_request.set()
        result = await first_request
        assert result.stage is LoginStage.CODE

        await service.cancel_login()
        assert disconnected is True
        assert not staging.exists()

    asyncio.run(verify_duplicate_request())


def test_phone_login_keeps_telethon_profile_if_conversion_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Keep the authorized session usable when TData conversion fails."""

    class FakeClient(SyntheticDesktopClient):
        async def connect(self) -> None:
            return None

        async def send_code_request(self, phone: str) -> SimpleNamespace:
            assert phone == "+12345678901"
            return SimpleNamespace(phone_code_hash="synthetic-code-hash")

        async def sign_in(self, *args, **kwargs) -> None:
            assert args == ("+12345678901", "12345")
            assert kwargs["phone_code_hash"] == "synthetic-code-hash"

        async def get_me(self) -> SimpleNamespace:
            return SimpleNamespace(id=987654321, first_name="Synthetic")

        async def disconnect(self) -> None:
            return None

        def is_connected(self) -> bool:
            return False

        async def ToTDesktop(self, *, flag, api):
            assert flag is session_module.UseCurrentSession
            assert api is session_module.API.TelegramDesktop
            raise OpenTeleException("synthetic conversion failure")

    client = FakeClient(987654321)

    def create_client(
        path: Path,
        *,
        unique_id: str,
        proxy_config: tuple | None,
    ) -> FakeClient:
        assert unique_id == "phone-login-8901"
        assert proxy_config is None
        create_session_database(path)
        return client

    monkeypatch.setattr(
        TelethonSessionService,
        "_create_client",
        staticmethod(create_client),
    )
    service = create_service(tmp_path)

    async def complete_flow():
        await service.request_login_code("+12345678901")
        return await service.submit_code("12345")

    result = asyncio.run(complete_flow())

    assert result.profile is not None
    assert result.conversion_failed is True
    assert result.profile.source_type == PROFILE_SOURCE_TELETHON
    assert (Path(result.profile.storage_path) / "account.session").is_file()
    assert not (Path(result.profile.storage_path) / "tdata").exists()


def test_refresh_records_authorized_session_metadata(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Refresh a synthetic session through a mocked authorized client."""
    service = create_service(tmp_path)
    profile_repository = ProfileRepository(Database(tmp_path / "database.sqlite"))
    profile_directory = tmp_path / "profiles" / "refresh-profile"
    profile_directory.mkdir(parents=True)
    create_session_database(profile_directory / "account.session")
    profile = profile_repository.add_profile(
        "Refresh profile",
        str(profile_directory),
        source_type=PROFILE_SOURCE_TELETHON,
    )

    class FakeClient(SyntheticDesktopClient):
        def __init__(self) -> None:
            super().__init__(123456789)

        async def connect(self) -> None:
            return None

        async def is_user_authorized(self) -> bool:
            return True

        async def get_me(self) -> SimpleNamespace:
            return SimpleNamespace(
                id=123456789,
                first_name="Ready",
                last_name="Account",
                username="ready_account",
                phone="12345678900",
            )

        def is_connected(self) -> bool:
            return False

    monkeypatch.setattr(
        TelethonSessionService,
        "_create_client",
        staticmethod(lambda *args, **kwargs: FakeClient()),
    )

    result = asyncio.run(service.refresh_profile(profile))

    assert result.status == "Ready"
    assert result.account is not None
    assert result.account.telegram_id == 123456789
    assert result.account.username == "ready_account"
    stored_profile = profile_repository.get_profile(profile.id)
    assert stored_profile is not None
    assert stored_profile.source_type == PROFILE_SOURCE_TDATA
    assert (profile_directory / "tdata" / "key_datas").is_file()
    assert not (profile_directory / "account.session").exists()


def test_refresh_preserves_authorized_session_when_conversion_fails(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Report conversion failure without discarding a valid Telethon session."""
    service = create_service(tmp_path)
    profile_repository = ProfileRepository(Database(tmp_path / "database.sqlite"))
    profile_directory = tmp_path / "profiles" / "refresh-profile"
    profile_directory.mkdir(parents=True)
    create_session_database(profile_directory / "account.session")
    profile = profile_repository.add_profile(
        "Refresh profile",
        str(profile_directory),
        source_type=PROFILE_SOURCE_TELETHON,
    )

    class FakeClient(SyntheticDesktopClient):
        async def connect(self) -> None:
            return None

        async def is_user_authorized(self) -> bool:
            return True

        async def get_me(self) -> SimpleNamespace:
            return SimpleNamespace(id=123456789, first_name="Ready")

        def is_connected(self) -> bool:
            return False

        async def ToTDesktop(self, *, flag, api):
            assert flag is session_module.UseCurrentSession
            assert api is session_module.API.TelegramDesktop
            raise OpenTeleException("synthetic conversion failure")

    client = FakeClient(123456789)
    monkeypatch.setattr(
        TelethonSessionService,
        "_create_client",
        staticmethod(lambda *args, **kwargs: client),
    )

    result = asyncio.run(service.refresh_profile(profile))

    assert result.status == "Ready"
    assert result.conversion_failed is True
    assert result.account is not None
    assert result.account.telegram_id == 123456789
    stored_profile = profile_repository.get_profile(profile.id)
    assert stored_profile is not None
    assert stored_profile.source_type == PROFILE_SOURCE_TELETHON
    assert (profile_directory / "account.session").is_file()
    assert not (profile_directory / "tdata").exists()
