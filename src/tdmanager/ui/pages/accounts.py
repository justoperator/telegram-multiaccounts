"""Globally searchable account metadata view."""

from collections.abc import Awaitable, Callable, Sequence

import flet as ft

from tdmanager.core.timezone import SYSTEM_TIMEZONE, format_datetime
from tdmanager.database.models import AccountRecord
from tdmanager.i18n.translator import Translator


class AccountsPageView:
    """Keep the searchable account view mounted while its results change."""

    def __init__(
        self,
        translator: Translator,
        accounts: Sequence[AccountRecord],
        search_query: str,
        on_search: Callable[[str], None],
        on_refresh: Callable[[int | None], Awaitable[None] | None],
        on_copy: Callable[[str], None],
        on_status_filter: Callable[[str], None] | None = None,
        status_filter: str = "all",
        timezone_name: str = SYSTEM_TIMEZONE,
    ) -> None:
        """Create stable search controls and an updateable account list."""
        self.translator = translator
        self.on_copy = on_copy
        self.timezone_name = timezone_name
        self.search_field = ft.TextField(
            label=translator.translate("Search accounts"),
            hint_text=translator.translate("Name, username, phone, ID..."),
            value=search_query,
            dense=True,
            expand=True,
            prefix_icon=ft.Icons.SEARCH,
            on_change=lambda event: on_search(event.control.value),
        )
        self.count_text = ft.Text(size=12, color=ft.Colors.ON_SURFACE_VARIANT)
        self.refresh_text = ft.Text(
            size=12,
            color=ft.Colors.PRIMARY,
            visible=False,
        )
        self.status_filter = ft.Dropdown(
            value=status_filter,
            width=160,
            dense=True,
            options=[
                ft.DropdownOption(key="all", text=translator.translate("All statuses")),
                ft.DropdownOption(
                    key="available", text=translator.translate("Available")
                ),
                ft.DropdownOption(
                    key="unavailable", text=translator.translate("Unavailable")
                ),
                ft.DropdownOption(key="unknown", text=translator.translate("Unknown")),
            ],
            on_select=(
                lambda event: (
                    on_status_filter(event.control.value)
                    if on_status_filter and isinstance(event.control.value, str)
                    else None
                )
            ),
        )
        self.list_view = ft.ListView(expand=True, spacing=8)
        self.empty_state = ft.Container(
            alignment=ft.Alignment.CENTER,
            expand=True,
            content=ft.Column(
                alignment=ft.MainAxisAlignment.CENTER,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                spacing=12,
                controls=[
                    ft.Icon(
                        ft.Icons.PERSON_OUTLINE,
                        color=ft.Colors.OUTLINE_VARIANT,
                        size=42,
                    ),
                    ft.Text(
                        translator.translate("No accounts found"),
                        size=16,
                        weight=ft.FontWeight.W_600,
                    ),
                    ft.Text(
                        translator.translate(
                            "Extract accounts from profiles on the Home page"
                        ),
                        color=ft.Colors.ON_SURFACE_VARIANT,
                        text_align=ft.TextAlign.CENTER,
                    ),
                ],
            ),
        )
        self.control = ft.Column(
            expand=True,
            spacing=8,
            controls=[
                ft.Row(
                    spacing=8,
                    controls=[
                        self.search_field,
                        self.status_filter,
                        ft.IconButton(
                            icon=ft.Icons.REFRESH,
                            tooltip=translator.translate("Refresh accounts"),
                            on_click=lambda _: on_refresh(None),
                        ),
                    ],
                ),
                self.count_text,
                self.refresh_text,
                self.list_view,
                self.empty_state,
            ],
        )
        self.update(accounts)

    def update(
        self,
        accounts: Sequence[AccountRecord],
        search_query: str | None = None,
        status_filter: str | None = None,
        refresh_status: str = "",
        timezone_name: str | None = None,
    ) -> None:
        """Update results without replacing the focused search control."""
        if search_query is not None and self.search_field.value != search_query:
            self.search_field.value = search_query
        if status_filter is not None:
            self.status_filter.value = status_filter
        self.refresh_text.value = refresh_status
        self.refresh_text.visible = bool(refresh_status)
        if timezone_name is not None:
            self.timezone_name = timezone_name
        self.count_text.value = self.translator.translate(
            "Found {count} accounts"
        ).format(count=len(accounts))
        self.list_view.controls = [
            _build_account_card(
                self.translator,
                account,
                self.on_copy,
                self.timezone_name,
            )
            for account in accounts
        ]
        self.list_view.visible = bool(accounts)
        self.empty_state.visible = not accounts


def build_accounts_page(
    translator: Translator,
    accounts: Sequence[AccountRecord],
    search_query: str,
    on_search: Callable[[str], None],
    on_refresh: Callable[[int | None], Awaitable[None] | None],
    on_copy: Callable[[str], None],
    on_status_filter: Callable[[str], None] | None = None,
    status_filter: str = "all",
    timezone_name: str = SYSTEM_TIMEZONE,
) -> AccountsPageView:
    """Build the global account list and its persistent search controls."""
    return AccountsPageView(
        translator,
        accounts,
        search_query,
        on_search,
        on_refresh,
        on_copy,
        on_status_filter,
        status_filter,
        timezone_name,
    )
