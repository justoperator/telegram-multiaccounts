"""Proxies page with full CRUD and assignment."""

from collections.abc import Awaitable, Callable, Sequence

import flet as ft

from tdmanager.core.timezone import SYSTEM_TIMEZONE, format_datetime
from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    ProfileProxyAssignment,
    ProfileRecord,
    ProxyRecord,
)
from tdmanager.i18n.translator import Translator


def build_proxies_page(
    page: ft.Page,
    translator: Translator,
    proxies: Sequence[ProxyRecord],
    profiles: Sequence[ProfileRecord],
    assignments: Sequence[ProfileProxyAssignment],
    on_add: Callable[[str, str, str, int, str | None, str | None, bool], bool],
    on_edit: Callable[[int, str, str, str, int, str | None, str | None, bool], bool],
    on_get_proxy: Callable[[int], ProxyRecord | None],
    on_delete: Callable[[int], None],
    on_test: Callable[[int], Awaitable[None] | None],
    on_test_all: Callable[[], Awaitable[None]],
    on_import_files: Callable[[], Awaitable[None]],
    on_import_text: Callable[[str], bool],
    on_assign: Callable[[int, int], None],
    on_remove_assignment: Callable[[int], None],
    timezone_name: str = SYSTEM_TIMEZONE,
) -> ft.Control:
    """Build a compact, scrollable proxy manager."""
    assignment_map = {a.profile_id: a for a in assignments}
    proxy_map = {p.id: p for p in proxies}
    proxy_rows = [
        _build_proxy_row(
            page,
            translator,
            proxy,
            assignment_map,
            profiles,
            on_edit,
            on_get_proxy,
            on_delete,
            on_test,
            on_assign,
            timezone_name,
        )
        for proxy in proxies
    ]
    assignment_rows = [
        _build_assignment_row(
            translator, assignment, proxy_map, profiles, on_remove_assignment
        )
        for assignment in assignments
    ]

    return ft.ListView(
        expand=True,
        spacing=12,
        padding=ft.Padding.only(top=8, bottom=16),
        controls=[
            ft.Column(
                spacing=2,
                controls=[
                    ft.Text(
                        translator.translate("Proxies"),
                        size=24,
                        weight=ft.FontWeight.W_600,
                    ),
                    ft.Text(
                        translator.translate(
                            "TData launches use assigned proxies only when the "
                            "Telegram Desktop proxy option is enabled in Settings."
                        ),
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                ],
            ),
            ft.Row(
                spacing=8,
                controls=[
                    ft.FilledButton(
                        content=ft.Row(
                            tight=True,
                            spacing=6,
                            controls=[
                                ft.Icon(ft.Icons.ADD),
                                ft.Text(translator.translate("Add Proxy")),
                            ],
                        ),
                        on_click=lambda _: _show_add_dialog(page, translator, on_add),
                    ),
                    ft.OutlinedButton(
                        content=ft.Row(
                            tight=True,
                            spacing=6,
                            controls=[
                                ft.Icon(ft.Icons.UPLOAD_FILE),
                                ft.Text(translator.translate("Import proxies")),
                            ],
                        ),
                        on_click=lambda _: _show_import_dialog(
                            page,
                            translator,
                            on_import_files,
                            on_import_text,
                        ),
                    ),
                    ft.OutlinedButton(
                        content=ft.Row(
                            tight=True,
                            spacing=6,
                            controls=[
                                ft.Icon(ft.Icons.SPEED),
                                ft.Text(translator.translate("Test all")),
                            ],
                        ),
                        disabled=not proxies,
                        on_click=on_test_all,
                    ),
                ],
            ),
            ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.DNS_OUTLINED, color=ft.Colors.PRIMARY),
                    ft.Text(
                        translator.translate("Proxies ({count})").format(
                            count=len(proxies)
                        ),
                        size=17,
                        weight=ft.FontWeight.W_600,
                    ),
                ],
            ),
            *(
                proxy_rows
                if proxy_rows
                else [
                    _empty_state(
                        translator,
                        "No proxies configured",
                        ft.Icons.DNS_OUTLINED,
                    )
                ]
            ),
            ft.Divider(height=1),
            ft.Row(
                spacing=8,
                controls=[
                    ft.Icon(ft.Icons.LINK_OUTLINED, color=ft.Colors.PRIMARY),
                    ft.Text(
                        translator.translate("Profile Assignments ({count})").format(
                            count=len(assignments)
                        ),
                        size=17,
                        weight=ft.FontWeight.W_600,
                    ),
                ],
            ),
            *(
                assignment_rows
                if assignment_rows
                else [
                    _empty_state(
                        translator,
                        "No proxy assignments",
                        ft.Icons.LINK_OFF,
                    )
                ]
            ),
        ],
    )
