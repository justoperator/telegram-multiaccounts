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

GITHUB_URL = "https://github.com/justoperator/telegram-multiaccounts"


class AppShell:
    """Compose the window header, navigation drawer, and page content."""

    def __init__(
        self,
        page: ft.Page,
        translator: Translator,
        settings: AppSettings,
        settings_store: SettingsStore,
        telegram_service: TelegramDesktopService,
        account_service: AccountService,
        import_export_service: ImportExportService,
        proxy_service: ProxyService,
        search_service: SearchService,
        telethon_session_service: TelethonSessionService,
    ) -> None:
        """Create a shell for the supplied Flet page."""
        self.page = page
        self.translator = translator
        self.settings = settings
        self.settings_store = settings_store
        self.telegram_service = telegram_service
        self.account_service = account_service
        self.import_export_service = import_export_service
        self.proxy_service = proxy_service
        self.proxy_import_service = ProxyImportService()
        self.search_service = search_service
        self.telethon_session_service = telethon_session_service
        self._selected_index = 0
        self._home_tab_index = 0
        self._profile_status = ""
        self._account_refresh_status = ""
        self._account_status_filter = "all"
        self._search_query = ""
        self._accounts_page = build_accounts_page(
            self.translator,
            self._get_visible_accounts(),
            self._search_query,
            self._on_search,
            self._on_refresh_accounts,
            self._on_copy_field,
            self._on_account_status_filter,
            self._account_status_filter,
            self.settings.timezone_name,
        )
        self._profile_picker = ft.FilePicker()
        self._import_picker = ft.FilePicker()
        self._session_picker = ft.FilePicker()
        self._proxy_import_picker = ft.FilePicker()
        self._executable_picker = ft.FilePicker()
        self._page_builders = self._build_page_builders()
        self._content = ft.AnimatedSwitcher(
            content=self._page_builders[0](),
            duration=180,
            reverse_duration=140,
            switch_in_curve=ft.AnimationCurve.EASE_IN_OUT,
            switch_out_curve=ft.AnimationCurve.EASE_IN_OUT,
            transition=ft.AnimatedSwitcherTransition.FADE,
            expand=True,
        )

    def _build_page_builders(self) -> tuple[Callable[[], ft.Control], ...]:
        """Create page factories using the current settings and services."""
        return (
            lambda: build_home_page(
                self.page,
                self.translator,
                self.telegram_service.list_profiles(),
                self._accounts_page.control,
                self._home_tab_index,
                self._profile_summaries(),
                self._on_home_tab_change,
                self._on_add_profile,
                self._on_launch_profile,
                self._on_remove_profile,
                self._on_rename_profile,
                self._open_profile_picker,
                self._open_import_picker,
                self._on_export_profile,
                self._on_merge_profiles,
                self._on_split_profile,
                self._profile_status,
                self.telegram_service.is_running,
                self._on_extract_accounts,
                self._open_session_picker,
                self._open_phone_login,
            ),
            lambda: build_proxies_page(
                self.page,
                self.translator,
                self.proxy_service.list_proxies(),
                self.telegram_service.list_profiles(),
                self.proxy_service.list_assignments(),
                self._on_add_proxy,
                self._on_edit_proxy,
                self._on_get_proxy_for_edit,
                self._on_delete_proxy,
                self._on_test_proxy,
                self._on_test_all_proxies,
                self._open_proxy_import_picker,
                self._on_import_proxy_text,
                self._on_assign_proxy,
                self._on_remove_assignment,
                self.settings.timezone_name,
            ),
            lambda: build_settings_page(
                self.translator,
                self.settings.theme_mode,
                self.settings.language,
                self.settings.telegram_executable_path,
                self.settings.profile_storage_path,
                self._on_theme_change,
                self._on_language_change,
                self._on_executable_change,
                self._on_storage_path_change,
                self._open_executable_picker,
                self._open_storage_picker,
                self.settings.timezone_name,
                self._on_timezone_change,
                self.proxy_service.list_proxies(active_only=True),
                self.settings.default_proxy_id,
                self._on_default_proxy_change,
                self.settings.telegram_desktop_proxy_enabled,
                self._on_telegram_desktop_proxy_change,
            ),
        )

    def _get_visible_accounts(self) -> Sequence[AccountRecord]:
        """Return accounts matching the current global search query."""
        accounts = (
            self.search_service.search(self._search_query)
            if self._search_query.strip()
            else self.account_service.list_accounts()
        )
        if self._account_status_filter == "available":
            return [account for account in accounts if account.status == "Ready"]
        if self._account_status_filter == "unavailable":
            return [
                account
                for account in accounts
                if account.status in {"LoginRequired", "LaunchError"}
            ]
        if self._account_status_filter == "unknown":
            return [account for account in accounts if account.status == "Unknown"]
        return accounts

    def _profile_summaries(self) -> dict[int, tuple[int | None, str]]:
        """Build account-count and proxy-assignment summaries for Home."""
        account_counts: dict[int, int] = {}
        for account in self.account_service.list_accounts():
            account_counts[account.profile_id] = (
                account_counts.get(account.profile_id, 0) + 1
            )
        proxy_names = {
            proxy.id: proxy.name for proxy in self.proxy_service.list_proxies()
        }
        assigned_proxy_ids = {
            assignment.profile_id: assignment.proxy_id
            for assignment in self.proxy_service.list_assignments()
        }
        return {
            profile.id: (
                account_counts.get(profile.id),
                proxy_names.get(
                    assigned_proxy_ids.get(profile.id, self.settings.default_proxy_id),
                    "",
                ),
            )
            for profile in self.telegram_service.list_profiles()
        }

    async def build(self) -> None:
        """Configure the compact desktop window and add its navigation shell."""
        self.page.title = self.translator.translate("Telegram Multiaccounts")
        icon_path = Path(__file__).resolve().parents[2] / "assets" / "icon.ico"
        if icon_path.is_file():
            self.page.window.icon = str(icon_path)
        self._apply_theme()
        self._apply_locale()

        self.page.window.width = 920
        self.page.window.height = 620
        self.page.window.min_width = 760
        self.page.window.min_height = 520
        self.page.window.resizable = True
        self.page.window.maximized = False
        self.page.window.full_screen = False
        await self.page.window.center()

        drawer = self._build_drawer()
        self.page.drawer = drawer
        self.page.services.extend(
            [
                self._profile_picker,
                self._import_picker,
                self._session_picker,
                self._proxy_import_picker,
                self._executable_picker,
            ]
        )
        self._root = ft.SafeArea(
            expand=True,
            content=ft.Column(
                expand=True,
                spacing=0,
                controls=[
                    self._build_header(),
                    ft.Container(
                        content=self._content,
                        expand=True,
                        padding=ft.Padding.symmetric(horizontal=18, vertical=14),
                    ),
                ],
            ),
        )
        self.page.add(self._root)

    def _build_header(self) -> ft.Control:
        """Build the hamburger header and application identity."""
        return ft.Container(
            padding=ft.Padding.only(left=10, right=18, top=6, bottom=6),
            content=ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=10,
                controls=[
                    ft.IconButton(
                        icon=ft.Icons.MENU,
                        tooltip=self.translator.translate("Open navigation"),
                        on_click=self._open_drawer,
                    ),
                    ft.Text(
                        self.translator.translate("Telegram Multiaccounts"),
                        size=16,
                        weight=ft.FontWeight.W_600,
                    ),
                ],
            ),
        )

    def _build_drawer(self) -> ft.NavigationDrawer:
        """Build the left navigation drawer and its footer."""
        return ft.NavigationDrawer(
            controls=[
                ft.Container(
                    padding=ft.Padding.only(left=18, top=14, right=18, bottom=8),
                    content=ft.Text(
                        self.translator.translate("Navigate"),
                        size=11,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                        weight=ft.FontWeight.W_600,
                    ),
                ),
                ft.NavigationDrawerDestination(
                    label=self.translator.translate("Home"),
                    icon=ft.Icons.HOME_OUTLINED,
                    selected_icon=ft.Icons.HOME,
                ),
                ft.NavigationDrawerDestination(
                    label=self.translator.translate("Proxies"),
                    icon=ft.Icons.ROUTER_OUTLINED,
                    selected_icon=ft.Icons.ROUTER,
                ),
                ft.NavigationDrawerDestination(
                    label=self.translator.translate("Settings"),
                    icon=ft.Icons.SETTINGS_OUTLINED,
                    selected_icon=ft.Icons.SETTINGS,
                ),
                ft.Container(expand=True),
                ft.Divider(height=1),
                ft.Container(
                    padding=ft.Padding.only(left=18, right=18, bottom=10),
                    content=ft.Column(
                        spacing=2,
                        controls=[
                            ft.Text(
                                self.translator.translate("Version {version}").format(
                                    version=__version__
                                ),
                                size=11,
                                color=ft.Colors.ON_SURFACE_VARIANT,
                            ),
                            ft.TextButton(
                                content=ft.Text(
                                    self.translator.translate("GitHub"),
                                    size=12,
                                ),
                                url=GITHUB_URL,
                                style=ft.ButtonStyle(padding=0),
                            ),
                        ],
                    ),
                ),
            ],
            on_change=self._on_navigation_change,
            selected_index=0,
            width=260,
        )

    async def _open_drawer(self, _: ft.ControlEvent) -> None:
        """Open the primary navigation drawer."""
        await self.page.show_drawer()

    async def _on_navigation_change(self, event: ft.ControlEvent) -> None:
        """Switch pages when the user selects a navigation destination."""
        selected_index = event.control.selected_index
        if not isinstance(selected_index, int) or not (
            0 <= selected_index < len(self._page_builders)
        ):
            raise ValueError("The selected navigation destination is invalid.")
        self._selected_index = selected_index
        self._content.content = self._page_builders[selected_index]()
        await self.page.close_drawer()
        self.page.update()

    async def _open_profile_picker(self, field: ft.TextField) -> None:
        """Choose an existing Telegram profile directory."""
        selected = await self._profile_picker.get_directory_path(
            dialog_title=self.translator.translate("Select Telegram profile folder")
        )
        if selected:
            field.value = selected
            field.error_text = None
            self.page.update()
