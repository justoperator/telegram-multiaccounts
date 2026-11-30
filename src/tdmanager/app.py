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
