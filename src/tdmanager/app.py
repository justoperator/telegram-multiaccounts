"""Application composition root."""

from dataclasses import replace
from pathlib import Path

import flet as ft

from tdmanager.core.paths import AppPaths
from tdmanager.core.settings import SettingsStore
from tdmanager.core.telegram_paths import detect_telegram_executable
from tdmanager.database.engine import Database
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
from tdmanager.services.telethon_session_service import TelethonSessionService
from tdmanager.ui.shell import AppShell


async def create_application(page: ft.Page) -> None:
    """Configure application services and render the initial page."""
    paths = AppPaths.for_user()
    paths.ensure_data_directory()
    settings_store = SettingsStore(paths.settings_file)
    settings = settings_store.load()
    if settings.profile_storage_path is None:
        settings = replace(
            settings,
            profile_storage_path=str(paths.profiles_directory),
        )
        settings_store.save(settings)
    if settings.telegram_executable_path is None:
        detected_path = detect_telegram_executable()
        if detected_path is not None:
            settings = replace(settings, telegram_executable_path=str(detected_path))
            settings_store.save(settings)
    database = Database(paths.database_file)

    # Repositories
    profile_repo = ProfileRepository(database)
    account_repo = AccountRepository(database)
    proxy_repo = ProxyRepository(database)
    assignment_repo = ProfileProxyAssignmentRepository(database)

    # Services
    account_service = AccountService(account_repo, profile_repo)
    proxy_service = ProxyService(proxy_repo, assignment_repo)
    search_service = SearchService(account_repo)
    telegram_service = TelegramDesktopService(
        profile_repo,
        settings.telegram_executable_path,
    )
    import_export_service = ImportExportService(
        profile_repo,
        account_repo,
        Path(settings.profile_storage_path),
        telegram_service.is_running,
    )
    telethon_session_service = TelethonSessionService(
        profile_repo,
        account_repo,
        Path(settings.profile_storage_path),
    )

    translator = Translator(settings.language)
    await AppShell(
        page,
        translator,
        settings,
        settings_store,
        telegram_service,
        account_service,
        import_export_service,
        proxy_service,
        search_service,
        telethon_session_service,
    ).build()
