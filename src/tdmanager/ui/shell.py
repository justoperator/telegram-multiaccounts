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

    async def _open_import_picker(self) -> None:
        """Select and import one or more ZIP profile archives."""
        selected = await self._import_picker.pick_files(
            dialog_title=self.translator.translate("Select profile archive"),
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["zip"],
            allow_multiple=True,
        )
        if not selected:
            return
        imported = 0
        failed = 0
        for item in selected:
            if not item.path:
                failed += 1
                continue
            path = Path(item.path)
            if self._on_import_profile(str(path), path.stem):
                imported += 1
            else:
                failed += 1
        self._show_message(
            self.translator.translate(
                "Imported {count} profiles; {failed} failed."
            ).format(count=imported, failed=failed)
        )

    async def _open_session_picker(self) -> None:
        """Select and import one or more Telethon session files."""
        selected = await self._session_picker.pick_files(
            dialog_title=self.translator.translate("Import Telethon sessions"),
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["session"],
            allow_multiple=True,
        )
        if not selected:
            return
        imported = 0
        ready = 0
        unavailable = 0
        failed = 0
        conversion_failed = 0
        session_file_retained = 0
        for item in selected:
            if not item.path:
                failed += 1
                continue
            try:
                profile = self.telethon_session_service.import_session_file(item.path)
            except (OSError, RuntimeError, ValueError, LookupError) as error:
                failed += 1
                message = (
                    str(error)
                    if isinstance(error, ValueError)
                    else self.translator.translate("session_import_failed")
                )
                self._profile_status = self.translator.translate(
                    "Session import failed: {error}"
                ).format(error=self.translator.translate(message))
                self._refresh_profiles()
                continue
            imported += 1
            self._profile_status = self.translator.translate(
                "Imported session {name}; checking authorization and converting "
                "to TData when possible..."
            ).format(name=profile.display_name)
            self._refresh_profiles()
            try:
                result = await self.telethon_session_service.refresh_profile(
                    profile,
                    self._profile_proxy_config(profile.id),
                )
                if result.status == "Ready":
                    ready += 1
                    conversion_failed += int(result.conversion_failed)
                    session_file_retained += int(result.session_file_retained)
                else:
                    unavailable += 1
            except (OSError, RuntimeError, ValueError, LookupError):
                unavailable += 1
                self._profile_status = self.translator.translate(
                    "Session authorization check failed."
                )
                self._refresh_profiles()
        self._refresh_profiles()
        message = self.translator.translate(
            "Imported {count} sessions; {ready} available, "
            "{unavailable} unavailable, {failed} failed."
        ).format(
            count=imported,
            ready=ready,
            unavailable=unavailable,
            failed=failed,
        )
        if conversion_failed:
            message += "\n" + self.translator.translate(
                "TData conversion failed for {count} session(s). They remain "
                "Telethon-only and cannot launch in Telegram Desktop."
            ).format(count=conversion_failed)
        if session_file_retained:
            message += "\n" + self.translator.translate(
                "The original .session file could not be removed from "
                "{count} converted profile(s)."
            ).format(count=session_file_retained)
        self._show_message(message)

    def _open_phone_login(self) -> None:
        """Open an explicit code/password login flow without storing secrets."""
        phone = ft.TextField(
            label=self.translator.translate("Phone number"),
            hint_text="+12345678900",
            autofocus=True,
            keyboard_type=ft.KeyboardType.PHONE,
        )
        code = ft.TextField(
            label=self.translator.translate("Telegram login code"),
            keyboard_type=ft.KeyboardType.NUMBER,
            visible=False,
        )
        password = ft.TextField(
            label=self.translator.translate("Two-step verification password"),
            password=True,
            can_reveal_password=True,
            visible=False,
        )
        proxy_options = [
            ft.DropdownOption(
                key=str(proxy.id),
                text=f"{proxy.name} · {proxy.host}:{proxy.port}",
            )
            for proxy in self.proxy_service.list_proxies(active_only=True)
        ]
        default_proxy = next(
            (
                option.key
                for option in proxy_options
                if option.key == str(self.settings.default_proxy_id)
            ),
            None,
        )
        proxy = ft.Dropdown(
            label=self.translator.translate("Proxy (optional)"),
            options=proxy_options,
            value=default_proxy,
        )
        status = ft.Text(
            self.translator.translate(
                "Enter your number to request a Telegram login code."
            ),
            size=12,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
        progress = ft.ProgressRing(width=18, height=18, visible=False)
        stage = {"value": "phone"}
        dialog = ft.AlertDialog(
            modal=True,
            title=ft.Text(self.translator.translate("Sign in with phone")),
            content=ft.Column(
                tight=True,
                spacing=12,
                controls=[proxy, phone, code, password, ft.Row([progress, status])],
            ),
        )
        advance_in_progress = False

        async def cancel(_: ft.ControlEvent) -> None:
            if advance_in_progress:
                return
            try:
                await self.telethon_session_service.cancel_login()
            except (OSError, RuntimeError):
                self._show_message(self.translator.translate("login_cleanup_failed"))
            self.page.pop_dialog()

        def complete_login(result: LoginProgress) -> None:
            if result.profile is None:
                raise RuntimeError("Completed phone login did not return a profile.")
            self.page.pop_dialog()
            if result.conversion_failed:
                message = self.translator.translate(
                    "Phone login complete, but TData conversion failed. The "
                    "session remains available for checks and cannot launch in "
                    "Telegram Desktop."
                )
            elif result.session_file_retained:
                message = self.translator.translate(
                    "Phone login complete, but the original .session file could "
                    "not be removed. The TData profile is ready."
                )
            else:
                message = self.translator.translate(
                    "Phone login complete: {name}"
                ).format(name=result.profile.display_name)
            self._profile_status = message
            self._refresh_profiles()
            self._show_message(message)

        async def advance(_: ft.ControlEvent) -> None:
            nonlocal advance_in_progress
            if advance_in_progress:
                return
            advance_in_progress = True
            continue_button.disabled = True
            cancel_button.disabled = True
            progress.visible = True
            status.value = self.translator.translate("Connecting to Telegram...")
            self.page.update()
            try:
                if stage["value"] == "phone":
                    proxy_config = (
                        self._proxy_config(proxy.value) if proxy.value else None
                    )
                    await self.telethon_session_service.request_login_code(
                        phone.value or "",
                        proxy_config,
                    )
                    stage["value"] = "code"
                    phone.visible = False
                    proxy.visible = False
                    code.visible = True
                    code.autofocus = True
                    status.value = self.translator.translate(
                        "Code sent. Enter the code from Telegram."
                    )
                elif stage["value"] == "code":
                    code.error_text = None
                    result = await self.telethon_session_service.submit_code(
                        code.value or ""
                    )
                    if result.stage == LoginStage.PASSWORD:
                        stage["value"] = "password"
                        code.visible = False
                        password.visible = True
                        password.autofocus = True
                        status.value = self.translator.translate(
                            "Two-step verification is enabled. Enter your password."
                        )
                    elif result.profile is not None:
                        complete_login(result)
                        return
                else:
                    password.error_text = None
                    result = await self.telethon_session_service.submit_password(
                        password.value or ""
                    )
                    if result.profile is not None:
                        complete_login(result)
                        return
            except LoginAlreadyInProgressError:
                status.value = self.translator.translate(
                    "A phone login request is already in progress."
                )
            except LoginFlowError as error:
                status.value = self.translator.translate(error.code)
                if stage["value"] == "phone":
                    await self.telethon_session_service.cancel_login()
                else:
                    code.error_text = (
                        self.translator.translate(error.code)
                        if stage["value"] == "code"
                        else None
                    )
                    password.error_text = (
                        self.translator.translate(error.code)
                        if stage["value"] == "password"
                        else None
                    )
            except (OSError, RuntimeError, ValueError, LookupError):
                status.value = self.translator.translate("login_failed")
                if stage["value"] == "phone":
                    await self.telethon_session_service.cancel_login()
            finally:
                advance_in_progress = False
                continue_button.disabled = False
                cancel_button.disabled = False
                progress.visible = False
                self.page.update()

        cancel_button = ft.TextButton(
            self.translator.translate("Cancel"),
            on_click=cancel,
        )
        continue_button = ft.FilledButton(
            self.translator.translate("Continue"),
            on_click=advance,
        )
        dialog.actions = [cancel_button, continue_button]
        self.page.show_dialog(dialog)

    def _proxy_config(self, proxy_id: str) -> tuple:
        """Resolve saved proxy credentials only for an explicit network action."""
        proxy = self.proxy_service.get_proxy(int(proxy_id))
        if proxy is None:
            raise LookupError("The selected proxy is no longer available.")
        return self.proxy_service.to_telethon_proxy(proxy)

    def _profile_proxy_config(self, profile_id: int) -> tuple | None:
        """Resolve a profile proxy, falling back to the application default."""
        assignment = self.proxy_service.get_profile_assignment(profile_id)
        proxy_id = (
            assignment.proxy_id
            if assignment is not None
            else self.settings.default_proxy_id
        )
        return self._proxy_config(str(proxy_id)) if proxy_id is not None else None

    async def _open_proxy_import_picker(self) -> None:
        """Select and import proxy definitions from supported files."""
        selected = await self._proxy_import_picker.pick_files(
            dialog_title=self.translator.translate("Import proxies"),
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["txt", "xml", "csv", "json"],
            allow_multiple=True,
        )
        if not selected:
            return
        imported = 0
        failed = 0
        for item in selected:
            if not item.path:
                failed += 1
                continue
            try:
                definitions = self.proxy_import_service.parse_file(item.path)
            except (OSError, ValueError) as error:
                self._show_message(
                    self.translator.translate("Proxy import failed: {error}").format(
                        error=error
                    )
                )
                failed += 1
                continue
            added, rejected, _ = self._save_proxy_definitions(definitions)
            imported += added
            failed += rejected
        self._refresh_proxies_page()
        self._show_message(
            self.translator.translate(
                "Imported {count} proxies; {failed} failed."
            ).format(count=imported, failed=failed)
        )

    async def _open_executable_picker(self, field: ft.TextField) -> None:
        """Choose the Telegram Desktop executable."""
        selected = await self._executable_picker.pick_files(
            dialog_title=self.translator.translate(
                "Select Telegram Desktop executable"
            ),
            file_type=ft.FilePickerFileType.CUSTOM,
            allowed_extensions=["exe"],
        )
        if selected and selected[0].path:
            field.value = selected[0].path
            self._on_executable_change(field)

    def _on_add_profile(self, path: str) -> None:
        """Register a profile directory without copying its contents."""
        try:
            self.telegram_service.register_profile(path)
        except (OSError, ValueError) as error:
            self._profile_status = self.translator.translate(str(error))
        else:
            self._profile_status = self.translator.translate("Profile added")
        self._refresh_profiles()
