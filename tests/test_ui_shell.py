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
# TODO: refactor this section later
