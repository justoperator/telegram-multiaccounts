"""Main Flet navigation shell."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

import flet as ft

from tdmanager import __version__
from tdmanager.core.settings import (
    SUPPORTED_LANGUAGES,
    SUPPORTED_THEME_MODES,
    AppSettings,
    SettingsStore,
    SettingsValidationError,
)
from tdmanager.database.models import (
    PROFILE_SOURCE_TELETHON,
    AccountRecord,
    ProxyRecord,
)
from tdmanager.i18n.translator import Translator
from tdmanager.services.account_service import AccountService
from tdmanager.services.import_export_service import ImportExportService
from tdmanager.services.proxy_import_service import ProxyDefinition, ProxyImportService
from tdmanager.services.proxy_service import ProxyService
from tdmanager.services.search_service import SearchService
from tdmanager.services.telegram_desktop import TelegramDesktopService
from tdmanager.services.telethon_session_service import (
    LoginAlreadyInProgressError,
    LoginFlowError,
    LoginProgress,
    LoginStage,
    TelethonSessionService,
)
from tdmanager.ui.pages.accounts import build_accounts_page
from tdmanager.ui.pages.home import build_home_page
from tdmanager.ui.pages.proxies import build_proxies_page
from tdmanager.ui.pages.settings import build_settings_page
from tdmanager.ui.theme import build_dark_theme, build_light_theme
# TODO: refactor this section later
