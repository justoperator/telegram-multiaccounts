"""Tests for the initial desktop navigation shell."""

import asyncio
import struct
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import flet as ft
import pytest

from tdmanager.app import create_application
from tdmanager.core.paths import AppPaths
from tdmanager.core.settings import SettingsStore
from tdmanager.database.engine import Database
from tdmanager.database.models import AccountRecord, ProfileRecord
from tdmanager.database.repositories import (
    AccountRepository,
    ProfileProxyAssignmentRepository,
    ProfileRepository,
    ProxyRepository,
)
from tdmanager.i18n.translator import Translator
from tdmanager.services.account_service import AccountService
from tdmanager.services.import_export_service import ImportExportService
from tdmanager.services.proxy_service import ProxyService
from tdmanager.services.search_service import SearchService
from tdmanager.services.telegram_desktop import TelegramDesktopService
from tdmanager.services.telethon_session_service import (
    LoginProgress,
    LoginStage,
    TelethonSessionService,
)
from tdmanager.ui.shell import AppShell
from tdmanager.ui.theme import build_dark_theme, build_light_theme


def create_shell(page: "FakePage", path: Path) -> AppShell:
    """Build a shell with isolated persisted settings."""
    settings_store = SettingsStore(path / "settings.json")
    settings = settings_store.load()
    database = Database(path / "database.sqlite")
    profile_repo = ProfileRepository(database)
    account_repo = AccountRepository(database)
    assignment_repo = ProfileProxyAssignmentRepository(database)
    telegram_service = TelegramDesktopService(profile_repo, None)
    return AppShell(
        page,
        Translator("en"),
        settings,
        settings_store,
        telegram_service,
        AccountService(account_repo, profile_repo),
        ImportExportService(
            profile_repo,
            account_repo,
            path / "profiles",
            telegram_service.is_running,
        ),
        ProxyService(ProxyRepository(database), assignment_repo),
        SearchService(account_repo),
        TelethonSessionService(profile_repo, account_repo, path / "profiles"),
    )


class FakeWindow:
    """Provide the window attributes used by AppShell."""

    def __init__(self) -> None:
        """Initialize mutable window settings."""
        self.width: int | float | None = None
        self.height: int | float | None = None
        self.min_width: int | float | None = None
        self.min_height: int | float | None = None
        self.resizable: bool | None = None
        self.maximized: bool | None = None
        self.full_screen: bool | None = None
        self.centered = False

    async def center(self) -> None:
        """Record the window centering request."""
        self.centered = True


class FakePage:
    """Provide the Flet page methods used by AppShell."""

    def __init__(self) -> None:
        """Initialize a minimal page test double."""
        self.window = FakeWindow()
        self.theme: ft.Theme | None = None
        self.dark_theme: ft.Theme | None = None
        self.theme_mode: ft.ThemeMode | None = None
        self.locale_configuration: ft.LocaleConfiguration | None = None
        self.drawer: ft.NavigationDrawer | None = None
        self.added_controls: list[ft.Control] = []
        self.services: list[ft.Service] = []
        self.drawer_opened = False
        self.drawer_closed = False
        self.updated = False
        self.dialogs: list[ft.Control] = []

    def add(self, *controls: ft.Control) -> None:
        """Capture controls added by the shell."""
        self.added_controls.extend(controls)

    async def show_drawer(self) -> None:
        """Accept requests to show the drawer."""
        self.drawer_opened = True

    async def close_drawer(self) -> None:
        """Record requests to close the drawer."""
        self.drawer_closed = True

    def update(self) -> None:
        """Record page updates."""
        self.updated = True

    def show_dialog(self, dialog: ft.Control) -> None:
        """Capture a dialog opened by a page."""
        self.dialogs.append(dialog)

    def pop_dialog(self) -> ft.Control | None:
        """Remove the most recently opened dialog."""
        return self.dialogs.pop() if self.dialogs else None


def test_shell_configures_compact_window_drawer_theme_and_locale(
    tmp_path: Path,
) -> None:
    """Build the window shell with supported locales and no fullscreen state."""
    page = FakePage()
    shell = create_shell(page, tmp_path)

    asyncio.run(shell.build())

    assert page.title == "Telegram Multiaccounts"
    icon_path = page.window.icon
    assert icon_path is not None
    assert Path(icon_path).is_file()
    assert Path(icon_path).name == "icon.ico"
    icon_data = Path(icon_path).read_bytes()
    reserved, image_type, image_count = struct.unpack_from("<HHH", icon_data)
    assert (reserved, image_type, image_count) == (0, 1, 6)
    for image_index in range(image_count):
        entry_offset = 6 + image_index * 16
        image_offset = struct.unpack_from("<I", icon_data, entry_offset + 12)[0]
        assert struct.unpack_from("<I", icon_data, image_offset)[0] == 40
    assert page.window.width == 920
    assert page.window.height == 620
    assert page.window.min_width == 760
    assert page.window.min_height == 520
    assert page.window.resizable is True
    assert page.window.maximized is False
    assert page.window.full_screen is False
    assert page.window.centered is True
    assert page.theme_mode is ft.ThemeMode.SYSTEM
    assert page.theme.color_scheme.primary == "#6938B5"
    assert page.theme.color_scheme.outline.startswith("#")
    assert page.dark_theme.color_scheme.primary == "#D0BCFF"
    assert page.dark_theme.color_scheme.outline.startswith("#")
    assert [str(locale) for locale in page.locale_configuration.supported_locales] == [
        "en_US",
        "uk_UA",
    ]
    assert isinstance(page.drawer, ft.NavigationDrawer)
    assert len(page.added_controls) == 1


def test_light_and_dark_themes_use_purple_component_outlines() -> None:
    """Keep control borders and interactive accents in the purple palette."""
    for theme in (build_light_theme(), build_dark_theme()):
        scheme = theme.color_scheme

        assert scheme.primary
        assert scheme.outline
        assert scheme.outline_variant
        assert theme.input_decoration_theme.border.side.color == scheme.outline
        assert theme.divider_theme.color == scheme.outline_variant
        assert theme.navigation_drawer_theme.icon_theme.color == scheme.primary
        assert theme.outlined_button_theme.style.side.color == scheme.outline
        assert theme.icon_button_theme.style.color == scheme.primary


def test_navigation_changes_page_and_closes_drawer(tmp_path: Path) -> None:
    """Switch content when a real drawer destination is selected."""
    page = FakePage()
    shell = create_shell(page, tmp_path)
    asyncio.run(shell.build())

    asyncio.run(
        shell._on_navigation_change(
            SimpleNamespace(control=SimpleNamespace(selected_index=1))
        )
    )

    assert page.drawer_closed is True
    assert page.updated is True


def test_account_status_filter_keeps_unknown_and_process_states_distinct(
    tmp_path: Path,
) -> None:
    """Only verified Ready records count as available accounts."""
    database = Database(tmp_path / "database.sqlite")
    repository = AccountRepository(database)
    for telegram_id, status in (
        (1, "Ready"),
        (2, "Unknown"),
        (3, "LoginRequired"),
        (4, "LaunchError"),
        (5, "Running"),
    ):
        repository.upsert_account(
            AccountRecord(
                profile_id=1,
                telegram_id=telegram_id,
                status=status,
            )
        )
    shell = create_shell(FakePage(), tmp_path)

    shell._account_status_filter = "available"
    assert [account.telegram_id for account in shell._get_visible_accounts()] == [1]
    shell._account_status_filter = "unavailable"
    assert {account.telegram_id for account in shell._get_visible_accounts()} == {3, 4}
    shell._account_status_filter = "unknown"
    assert [account.telegram_id for account in shell._get_visible_accounts()] == [2]


def test_phone_login_opens_a_localized_step_based_dialog(tmp_path: Path) -> None:
    """Render the login dialog with the selected app default proxy."""
    page = FakePage()
    shell = create_shell(page, tmp_path)
    proxy = shell.proxy_service.add_proxy(
        "Default",
        "socks5",
        "proxy.example",
        1080,
    )
    shell.settings = replace(shell.settings, default_proxy_id=proxy.id)

    shell._open_phone_login()

    dialog = page.dialogs[-1]
    assert isinstance(dialog, ft.AlertDialog)
    assert dialog.title.value == "Sign in with phone"
    assert isinstance(dialog.content, ft.Column)
    assert len(dialog.content.controls) == 5
    proxy_dropdown, phone, code, password = dialog.content.controls[:4]
    assert isinstance(proxy_dropdown, ft.Dropdown)
    assert proxy_dropdown.value == str(proxy.id)
    assert isinstance(phone, ft.TextField)
    assert phone.visible is True
    assert isinstance(code, ft.TextField)
    assert code.visible is False
    assert isinstance(password, ft.TextField)
    assert password.visible is False


def test_phone_login_ignores_duplicate_continue_clicks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Disable login actions while a request is pending and ignore extra clicks."""
    page = FakePage()
    shell = create_shell(page, tmp_path)
    shell._open_phone_login()
    dialog = page.dialogs[-1]
    phone = dialog.content.controls[1]
    phone.value = "+12345678901"
    cancel_button, continue_button = dialog.actions
    request_started = asyncio.Event()
    finish_request = asyncio.Event()
    request_count = 0

    async def request_login_code(
        phone_number: str,
        proxy_config: tuple | None,
    ) -> LoginProgress:
        nonlocal request_count
        assert phone_number == "+12345678901"
        assert proxy_config is None
        request_count += 1
        request_started.set()
        await finish_request.wait()
        return LoginProgress(LoginStage.CODE)

    monkeypatch.setattr(
        shell.telethon_session_service,
        "request_login_code",
        request_login_code,
    )

    async def click_twice() -> None:
        first_click = asyncio.create_task(continue_button.on_click(SimpleNamespace()))
        await request_started.wait()
        assert continue_button.disabled is True
        assert cancel_button.disabled is True

        await continue_button.on_click(SimpleNamespace())
        assert request_count == 1

        finish_request.set()
        await first_click
        assert request_count == 1
        assert continue_button.disabled is False
        assert cancel_button.disabled is False

    asyncio.run(click_twice())
