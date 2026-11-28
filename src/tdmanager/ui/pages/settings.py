"""Settings page with appearance, language, executable, and storage path."""

from collections.abc import Awaitable, Callable, Sequence

import flet as ft

from tdmanager.core.timezone import (
    SYSTEM_TIMEZONE,
    get_available_timezones,
)
from tdmanager.database.models import ProxyRecord
from tdmanager.i18n.translator import Translator


def build_settings_page(
    translator: Translator,
    theme_mode: str,
    language: str,
    executable_path: str | None,
    storage_path: str | None,
    on_theme_change: Callable[[ft.ControlEvent], None],
    on_language_change: Callable[[ft.ControlEvent], None],
    on_executable_change: Callable[[ft.TextField], None],
    on_storage_path_change: Callable[[ft.TextField], None],
    on_pick_executable: Callable[[ft.TextField], Awaitable[None] | None],
    on_pick_storage: Callable[[ft.TextField], Awaitable[None] | None],
    timezone_name: str,
    on_timezone_change: Callable[[ft.ControlEvent], None],
    proxies: Sequence[ProxyRecord],
    default_proxy_id: int | None,
    on_default_proxy_change: Callable[[ft.ControlEvent], None],
    telegram_desktop_proxy_enabled: bool,
    on_telegram_desktop_proxy_change: Callable[[ft.ControlEvent], None],
) -> ft.Control:
    """Build appearance, network, language, executable, and storage controls."""
    executable_field = ft.TextField(
        label=translator.translate("Telegram Desktop executable"),
        value=executable_path or "",
        hint_text=translator.translate("Path to Telegram.exe"),
        dense=True,
        expand=True,
        on_submit=lambda event: on_executable_change(event.control),
    )
    storage_field = ft.TextField(
        label=translator.translate("Profile storage directory"),
        value=storage_path or "",
        hint_text=translator.translate("Directory for imported profiles"),
        dense=True,
        expand=True,
        on_submit=lambda event: on_storage_path_change(event.control),
    )
    timezone_options = [
        ft.DropdownOption(
            key=SYSTEM_TIMEZONE,
            text=translator.translate("Use system time zone"),
        ),
        *[
            ft.DropdownOption(key=zone_name, text=zone_name)
            for zone_name in get_available_timezones()
        ],
    ]
    return ft.ListView(
        expand=True,
        spacing=12,
        padding=ft.Padding.only(top=8, bottom=16),
        controls=[
            # Appearance section
            ft.Card(
                content=ft.Container(
                    padding=ft.Padding.all(16),
                    content=ft.Column(
                        spacing=12,
                        controls=[
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(ft.Icons.PALETTE_OUTLINED, size=18),
                                    ft.Text(
                                        translator.translate("Appearance"),
                                        size=15,
                                        weight=ft.FontWeight.W_600,
                                    ),
                                ],
                            ),
                            ft.Dropdown(
                                label=translator.translate("Theme"),
                                value=theme_mode,
                                width=260,
                                dense=True,
                                leading_icon=ft.Icons.BRIGHTNESS_6_OUTLINED,
                                options=[
                                    ft.DropdownOption(
                                        key="system",
                                        text=translator.translate("System"),
                                        leading_icon=ft.Icons.BRIGHTNESS_AUTO_OUTLINED,
                                    ),
                                    ft.DropdownOption(
                                        key="light",
                                        text=translator.translate("Light"),
                                        leading_icon=ft.Icons.LIGHT_MODE_OUTLINED,
                                    ),
                                    ft.DropdownOption(
                                        key="dark",
                                        text=translator.translate("Dark"),
                                        leading_icon=ft.Icons.DARK_MODE_OUTLINED,
                                    ),
                                ],
                                on_select=on_theme_change,
                            ),
                            ft.Dropdown(
                                label=translator.translate("Language"),
                                value=language,
                                width=260,
                                dense=True,
                                leading_icon=ft.Icons.LANGUAGE,
                                options=[
                                    ft.DropdownOption(
                                        key="en",
                                        text=translator.translate("English"),
                                    ),
                                    ft.DropdownOption(
                                        key="uk",
                                        text=translator.translate("Ukrainian"),
                                    ),
                                ],
                                on_select=on_language_change,
                            ),
                        ],
                    ),
                ),
            ),
            ft.Card(
                content=ft.Container(
                    padding=ft.Padding.all(16),
                    content=ft.Column(
                        spacing=12,
                        controls=[
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(ft.Icons.PUBLIC, size=18),
                                    ft.Text(
                                        translator.translate("Date and time"),
                                        size=15,
                                        weight=ft.FontWeight.W_600,
                                    ),
                                ],
                            ),
                            ft.Dropdown(
                                label=translator.translate("Time zone"),
                                value=timezone_name,
                                width=360,
                                dense=True,
                                enable_filter=True,
                                enable_search=True,
                                menu_height=360,
                                helper_text=translator.translate(
                                    "Search by city or IANA time-zone name."
                                ),
                                options=timezone_options,
                                on_select=on_timezone_change,
                            ),
                        ],
                    ),
                ),
            ),
            ft.Card(
                content=ft.Container(
                    padding=ft.Padding.all(16),
                    content=ft.Column(
                        spacing=12,
                        controls=[
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(ft.Icons.LINK, size=18),
                                    ft.Text(
                                        translator.translate("Network"),
                                        size=15,
                                        weight=ft.FontWeight.W_600,
                                    ),
                                ],
                            ),
                            ft.Switch(
                                label=translator.translate(
                                    "Use proxy with Telegram Desktop"
                                ),
                                value=telegram_desktop_proxy_enabled,
                                on_change=on_telegram_desktop_proxy_change,
                            ),
                            ft.Text(
                                translator.translate(
                                    "When enabled, TData profile launches use the "
                                    "assigned proxy or default proxy. Applies to "
                                    "new launches; keep Telegram "
                                    "Multiaccounts open while "
                                    "Telegram Desktop is running. Telegram may "
                                    "retain previously added proxies, which you "
                                    "can disable in its own network settings."
                                ),
                                size=12,
                                color=ft.Colors.ON_SURFACE_VARIANT,
                            ),
                            ft.Dropdown(
                                label=translator.translate("Default proxy"),
                                value=(
                                    str(default_proxy_id)
                                    if any(
                                        proxy.id == default_proxy_id
                                        for proxy in proxies
                                    )
                                    else "none"
                                ),
                                width=420,
                                dense=True,
                                helper_text=translator.translate(
                                    "Used for Telegram API requests. TData "
                                    "launches use it only when the Telegram "
                                    "Desktop proxy option above is enabled."
                                ),
                                options=[
                                    ft.DropdownOption(
                                        key="none",
                                        text=translator.translate("No default proxy"),
                                    ),
                                    *[
                                        ft.DropdownOption(
                                            key=str(proxy.id),
                                            text=(
                                                f"{proxy.name} · "
                                                f"{proxy.host}:{proxy.port}"
                                            ),
                                        )
                                        for proxy in proxies
                                    ],
                                ],
                                on_select=on_default_proxy_change,
                            ),
                        ],
                    ),
                ),
            ),
            # Paths section
            ft.Card(
                content=ft.Container(
                    padding=ft.Padding.all(16),
                    content=ft.Column(
                        spacing=12,
                        controls=[
                            ft.Row(
                                spacing=8,
                                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                                controls=[
                                    ft.Icon(ft.Icons.FOLDER_OUTLINED, size=18),
                                    ft.Text(
                                        translator.translate("Paths"),
                                        size=15,
                                        weight=ft.FontWeight.W_600,
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[
                                    executable_field,
                                    ft.IconButton(
                                        icon=ft.Icons.FOLDER_OPEN_OUTLINED,
                                        tooltip=translator.translate("Browse"),
                                        on_click=lambda _: on_pick_executable(
                                            executable_field
                                        ),
                                    ),
                                ],
                            ),
                            ft.Row(
                                spacing=8,
                                controls=[
                                    storage_field,
                                    ft.IconButton(
                                        icon=ft.Icons.FOLDER_OPEN_OUTLINED,
                                        tooltip=translator.translate("Browse"),
                                        on_click=lambda _: on_pick_storage(
                                            storage_field
                                        ),
                                    ),
                                ],
                            ),
                        ],
                    ),
                ),
            ),
        ],
    )
