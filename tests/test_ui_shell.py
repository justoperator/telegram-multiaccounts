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


def test_telethon_uses_profile_proxy_before_application_default(
    tmp_path: Path,
) -> None:
    """Use a saved per-profile proxy first and default only as fallback."""
    shell = create_shell(FakePage(), tmp_path)
    profile_directory = tmp_path / "profile"
    tdata_directory = profile_directory / "tdata"
    tdata_directory.mkdir(parents=True)
    (tdata_directory / "key_datas").write_bytes(b"synthetic")
    profile = shell.telegram_service.register_profile(str(profile_directory))
    default_proxy = shell.proxy_service.add_proxy(
        "Default",
        "socks5",
        "default.example",
        1080,
    )
    assigned_proxy = shell.proxy_service.add_proxy(
        "Assigned",
        "socks5",
        "assigned.example",
        1081,
    )
    proxy_control = SimpleNamespace(value=str(default_proxy.id), error_text=None)
    shell._on_default_proxy_change(SimpleNamespace(control=proxy_control))

    assert shell.settings.default_proxy_id == default_proxy.id
    assert SettingsStore(tmp_path / "settings.json").load().default_proxy_id == (
        default_proxy.id
    )

    assert shell._profile_proxy_config(profile.id) == (
        shell.proxy_service.to_telethon_proxy(default_proxy)
    )

    shell.proxy_service.assign_proxy_to_profile(profile.id, assigned_proxy.id)

    assert shell._profile_proxy_config(profile.id) == (
        shell.proxy_service.to_telethon_proxy(assigned_proxy)
    )


def test_desktop_proxy_toggle_persists_and_skips_proxy_on_launch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Disable the Desktop bridge for future launches without changing Telethon."""
    shell = create_shell(FakePage(), tmp_path)
    profile_directory = tmp_path / "profile"
    tdata_directory = profile_directory / "tdata"
    tdata_directory.mkdir(parents=True)
    (tdata_directory / "key_data").write_bytes(b"synthetic")
    profile = shell.telegram_service.register_profile(str(profile_directory))
    proxy = shell.proxy_service.add_proxy(
        "Assigned",
        "socks5",
        "assigned.example",
        1080,
    )
    shell.proxy_service.assign_proxy_to_profile(profile.id, proxy.id)
    control = SimpleNamespace(value=False)
    launched: dict[str, object] = {}

    def fake_launch(
        launch_profile: ProfileRecord,
        proxy_config: object = None,
    ) -> int:
        launched["profile_id"] = launch_profile.id
        launched["proxy_config"] = proxy_config
        return 4321

    monkeypatch.setattr(shell.telegram_service, "launch", fake_launch)

    shell._on_telegram_desktop_proxy_change(SimpleNamespace(control=control))
    shell._on_launch_profile(profile.id)

    assert shell.settings.telegram_desktop_proxy_enabled is False
    assert (
        SettingsStore(tmp_path / "settings.json").load().telegram_desktop_proxy_enabled
        is False
    )
    assert launched["profile_id"] == profile.id
    assert launched["proxy_config"] is None


def test_settings_page_shows_telegram_desktop_proxy_toggle(
    tmp_path: Path,
) -> None:
    """Expose the persisted Desktop proxy preference in Network settings."""
    shell = create_shell(FakePage(), tmp_path)

    settings_page = shell._page_builders[2]()

    assert isinstance(settings_page, ft.ListView)
    network_card = settings_page.controls[2]
    assert isinstance(network_card, ft.Card)
    network_controls = network_card.content.content.controls
    proxy_toggle = network_controls[1]
    assert isinstance(proxy_toggle, ft.Switch)
    assert proxy_toggle.label == "Use proxy with Telegram Desktop"
    assert proxy_toggle.value is True


def test_refresh_shows_a_completion_message(tmp_path: Path) -> None:
    """Provide visible feedback even when there are no profiles to check."""
    page = FakePage()
    shell = create_shell(page, tmp_path)

    asyncio.run(shell._on_refresh_accounts())

    assert isinstance(page.dialogs[-1], ft.SnackBar)
    assert (
        page.dialogs[-1].content.value == "Refresh complete: 0 checked, 0 unavailable."
    )


def test_time_zone_setting_persists_and_updates_account_timestamp(
    tmp_path: Path,
) -> None:
    """Apply the selected IANA zone to already-rendered account timestamps."""
    database = Database(tmp_path / "database.sqlite")
    AccountRepository(database).upsert_account(
        AccountRecord(
            profile_id=1,
            telegram_id=123456,
            status="Ready",
            last_checked_at=datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc),
        )
    )
    page = FakePage()
    shell = create_shell(page, tmp_path)
    control = ft.Dropdown(value="Europe/Kyiv")

    shell._on_timezone_change(SimpleNamespace(control=control))

    assert shell.settings.timezone_name == "Europe/Kyiv"
    assert SettingsStore(tmp_path / "settings.json").load().timezone_name == (
        "Europe/Kyiv"
    )
    card = shell._accounts_page.list_view.controls[0]
    timestamp = card.content.content.controls[-1]
    assert "2026-01-15 14:00" in timestamp.value


def test_settings_page_offers_searchable_iana_time_zones(tmp_path: Path) -> None:
    """Make the system default and searchable IANA zones available to the user."""
    shell = create_shell(FakePage(), tmp_path)

    settings_page = shell._page_builders[2]()
    timezone_card = settings_page.controls[1]
    timezone_dropdown = timezone_card.content.content.controls[1]

    assert isinstance(timezone_dropdown, ft.Dropdown)
    assert timezone_dropdown.value == "system"
    assert timezone_dropdown.enable_filter is True
    assert any(option.key == "Europe/Kyiv" for option in timezone_dropdown.options)


def test_proxy_page_builds_saved_proxy_cards(tmp_path: Path) -> None:
    """Render saved proxy definitions in the scrollable proxy manager."""
    page = FakePage()
    shell = create_shell(page, tmp_path)
    shell.proxy_service.add_proxy("Home", "socks5", "127.0.0.1", 1080)
    asyncio.run(shell.build())

    asyncio.run(
        shell._on_navigation_change(
            SimpleNamespace(control=SimpleNamespace(selected_index=1))
        )
    )

    assert isinstance(shell._content.content, ft.ListView)
    assert any(
        isinstance(control, ft.Container)
        and control.bgcolor == ft.Colors.SURFACE_CONTAINER_LOW
        for control in shell._content.content.controls
    )


def test_proxy_page_opens_add_and_import_dialogs(tmp_path: Path) -> None:
    """Keep proxy creation and import in focused, functional dialogs."""
    page = FakePage()
    shell = create_shell(page, tmp_path)
    proxy_page = shell._page_builders[1]()
    toolbar = proxy_page.controls[1]

    toolbar.controls[0].on_click(SimpleNamespace())
    assert isinstance(page.dialogs[-1], ft.AlertDialog)
    assert isinstance(page.dialogs[-1].content, ft.Container)
    assert page.dialogs[-1].content.width == 520
    assert isinstance(page.dialogs[-1].content.content, ft.Column)
    assert len(page.dialogs[-1].content.content.controls) == 4
    assert isinstance(page.dialogs[-1].actions[-1], ft.FilledButton)
    page.pop_dialog()

    toolbar.controls[1].on_click(SimpleNamespace())
    assert isinstance(page.dialogs[-1], ft.AlertDialog)
    assert isinstance(page.dialogs[-1].content, ft.Container)
    assert page.dialogs[-1].content.width == 520


def test_hamburger_opens_the_navigation_drawer(tmp_path: Path) -> None:
    """Open the drawer through the asynchronous Flet event handler."""
    page = FakePage()
    shell = create_shell(page, tmp_path)

    asyncio.run(shell._open_drawer(SimpleNamespace()))

    assert page.drawer_opened is True


def test_theme_selection_persists_and_updates_flet_page(tmp_path: Path) -> None:
    """Store a manual theme selection and apply it immediately."""
    page = FakePage()
    shell = create_shell(page, tmp_path)

    shell._on_theme_change(SimpleNamespace(control=SimpleNamespace(value="dark")))

    assert page.theme_mode is ft.ThemeMode.DARK
    assert page.updated is True
    assert SettingsStore(tmp_path / "settings.json").load().theme_mode == "dark"


def test_language_selection_persists_and_updates_flet_locale(tmp_path: Path) -> None:
    """Apply the supported UI language without restarting the app."""
    page = FakePage()
    shell = create_shell(page, tmp_path)
    asyncio.run(shell.build())

    shell._on_language_change(SimpleNamespace(control=SimpleNamespace(value="uk")))

    assert shell.translator.language == "uk"
    assert page.locale_configuration.current_locale.language_code == "uk"
    assert SettingsStore(tmp_path / "settings.json").load().language == "uk"
    assert page.updated is True


def test_executable_path_is_validated_and_persisted(tmp_path: Path) -> None:
    """Keep the launcher and settings synchronized after selecting Telegram."""
    page = FakePage()
    shell = create_shell(page, tmp_path)
    executable = tmp_path / "Telegram.exe"
    executable.touch()
    field = ft.TextField(value=str(executable))

    shell._on_executable_change(field)

    assert field.error_text is None
    assert shell.telegram_service._executable_path == str(executable.resolve())
    assert SettingsStore(
        tmp_path / "settings.json"
    ).load().telegram_executable_path == str(executable)


def test_application_initializes_settings_and_database_in_user_data(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Compose the application using isolated paths without touching user data."""
    monkeypatch.setattr(
        AppPaths,
        "for_user",
        classmethod(lambda cls: AppPaths(tmp_path)),
    )
    page = FakePage()

    asyncio.run(create_application(page))

    assert (tmp_path / "settings.json").is_file()
    assert (tmp_path / "database.sqlite").is_file()
    assert isinstance(page.drawer, ft.NavigationDrawer)
