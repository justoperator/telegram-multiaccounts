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


def _empty_state(
    translator: Translator,
    message: str,
    icon: str,
) -> ft.Control:
    """Build a quiet empty state for proxy sections."""
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=16, vertical=22),
        border_radius=14,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        content=ft.Row(
            spacing=10,
            controls=[
                ft.Icon(icon, color=ft.Colors.OUTLINE),
                ft.Text(
                    translator.translate(message),
                    color=ft.Colors.ON_SURFACE_VARIANT,
                ),
            ],
        ),
    )


class _ProxyForm(ft.Column):
    """Form for adding/editing a proxy."""

    def __init__(
        self,
        translator: Translator,
        on_submit: Callable[[str, str, str, int, str | None, str | None, bool], bool],
        proxy: ProxyRecord | None = None,
    ):
        super().__init__(spacing=12, tight=True)
        self.translator = translator
        self.on_submit = on_submit
        self.proxy = proxy

        self.name_field = ft.TextField(
            label=translator.translate("Name"),
            value=proxy.name if proxy else "",
            dense=True,
            expand=True,
        )
        self.type_dropdown = ft.Dropdown(
            label=translator.translate("Type"),
            value=proxy.proxy_type if proxy else "socks5",
            width=150,
            options=[
                ft.dropdown.Option("socks5", "SOCKS5"),
                ft.dropdown.Option("socks4", "SOCKS4"),
                ft.dropdown.Option("http", "HTTP"),
            ],
        )
        self.host_field = ft.TextField(
            label=translator.translate("Host"),
            value=proxy.host if proxy else "",
            dense=True,
            expand=True,
        )
        self.port_field = ft.TextField(
            label=translator.translate("Port"),
            value=str(proxy.port) if proxy else "",
            dense=True,
            input_filter=ft.NumbersOnlyInputFilter(),
            width=120,
        )
        self.username_field = ft.TextField(
            label=translator.translate("Username (optional)"),
            value=proxy.username if proxy else "",
            dense=True,
            expand=True,
        )
        self.password_field = ft.TextField(
            label=translator.translate("Password (optional)"),
            value=proxy.password if proxy else "",
            dense=True,
            password=True,
            can_reveal_password=True,
            expand=True,
        )
        self.rdns_checkbox = ft.Checkbox(
            label=translator.translate("Remote DNS (rdns)"),
            value=proxy.rdns if proxy else True,
        )

        self.controls = [
            ft.Row(
                spacing=8,
                controls=[
                    self.name_field,
                    self.type_dropdown,
                ],
            ),
            ft.Row(
                spacing=8,
                controls=[
                    self.host_field,
                    self.port_field,
                ],
            ),
            ft.Row(
                spacing=8,
                controls=[
                    self.username_field,
                    self.password_field,
                ],
            ),
            self.rdns_checkbox,
        ]

    def _submit(self, _: ft.ControlEvent) -> None:
        self.name_field.error_text = None
        self.host_field.error_text = None
        self.port_field.error_text = None
        name = (self.name_field.value or "").strip()
        host = (self.host_field.value or "").strip()
        username = (self.username_field.value or "").strip() or None
        password = (self.password_field.value or "").strip() or None

        if not name:
            self.name_field.error_text = self.translator.translate(
                "A proxy name is required."
            )
        if not host:
            self.host_field.error_text = self.translator.translate(
                "Proxy host is required."
            )
        try:
            port = int(self.port_field.value) if self.port_field.value else 0
        except ValueError:
            port = 0
        if not 1 <= port <= 65535:
            self.port_field.error_text = self.translator.translate(
                "Port must be between 1 and 65535"
            )
        if (
            self.name_field.error_text
            or self.host_field.error_text
            or self.port_field.error_text
        ):
            self.update()
            return

        self.on_submit(
            name,
            self.type_dropdown.value,
            host,
            port,
            username,
            password,
            self.rdns_checkbox.value,
        )


def _show_add_dialog(
    page: ft.Page,
    translator: Translator,
    on_add: Callable[[str, str, str, int, str | None, str | None, bool], bool],
) -> None:
    """Keep proxy creation in a focused modal instead of the page flow."""

    def save(
        name: str,
        proxy_type: str,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        rdns: bool,
    ) -> bool:
        if on_add(name, proxy_type, host, port, username, password, rdns):
            page.pop_dialog()
            return True
        return False

    form = _ProxyForm(translator, save)
    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(translator.translate("Add Proxy")),
            content=ft.Container(width=520, content=form),
            actions=[
                ft.TextButton(
                    translator.translate("Cancel"),
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.FilledButton(
                    translator.translate("Add"),
                    on_click=form._submit,
                ),
            ],
        )
    )


def _show_import_dialog(
    page: ft.Page,
    translator: Translator,
    on_import_files: Callable[[], Awaitable[None]],
    on_import_text: Callable[[str], bool],
) -> None:
    """Offer file import and direct cURL/URL paste in one focused dialog."""
    proxy_text = ft.TextField(
        label=translator.translate("Proxy URLs or cURL commands"),
        hint_text=translator.translate("One proxy or cURL command per line"),
        multiline=True,
        min_lines=3,
        max_lines=7,
        autofocus=True,
    )

    async def choose_files(_: ft.ControlEvent) -> None:
        page.pop_dialog()
        await on_import_files()

    def import_text(_: ft.ControlEvent) -> None:
        if on_import_text(proxy_text.value):
            page.pop_dialog()

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(translator.translate("Import proxies")),
            content=ft.Container(
                width=520,
                content=ft.Column(
                    tight=True,
                    spacing=10,
                    controls=[
                        ft.Text(
                            translator.translate(
                                "Supports cURL, text, XML, CSV, and JSON exports."
                            ),
                            size=12,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                        proxy_text,
                    ],
                ),
            ),
            actions=[
                ft.TextButton(
                    translator.translate("Choose files"),
                    on_click=choose_files,
                ),
                ft.TextButton(
                    translator.translate("Cancel"),
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.FilledButton(
                    translator.translate("Import"),
                    on_click=import_text,
                ),
            ],
        )
    )


def _proxy_status_color(proxy: ProxyRecord) -> str:
    """Return a color for the proxy's latest connectivity result."""
    if not proxy.is_active or not proxy.last_tested_at or not proxy.test_result:
        return ft.Colors.GREY
    if "succeeded" in proxy.test_result.lower():
        return ft.Colors.GREEN
    return ft.Colors.RED


def _build_proxy_row(
    page: ft.Page,
    translator: Translator,
    proxy: ProxyRecord,
    assignment_map: dict[int, ProfileProxyAssignment],
    profiles: Sequence[ProfileRecord],
    on_edit: Callable[[int, str, str, str, int, str | None, str | None, bool], bool],
    on_get_proxy: Callable[[int], ProxyRecord | None],
    on_delete: Callable[[int], None],
    on_test: Callable[[int], Awaitable[None] | None],
    on_assign: Callable[[int, int], None],
    timezone_name: str = SYSTEM_TIMEZONE,
) -> ft.Control:
    """Build a compact proxy card with actions grouped by purpose."""
    selected_profile = next(
        (
            str(profile_id)
            for profile_id, assignment in assignment_map.items()
            if assignment.proxy_id == proxy.id
        ),
        None,
    )
    assignment_picker = ft.Dropdown(
        hint_text=translator.translate("Assign to session"),
        value=selected_profile,
        dense=True,
        expand=True,
        options=[
            ft.DropdownOption(key=str(profile.id), text=profile.display_name)
            for profile in profiles
        ],
        on_select=lambda event: assign(event),
    )

    def assign(_: ft.ControlEvent) -> None:
        if assignment_picker.value:
            on_assign(int(assignment_picker.value), proxy.id)

    def edit(_: ft.ControlEvent) -> None:
        proxy_with_credentials = on_get_proxy(proxy.id)
        if proxy_with_credentials is not None:
            _show_edit_dialog(
                page,
                translator,
                proxy_with_credentials,
                on_edit,
            )

    test_status = ""
    if proxy.last_tested_at:
        test_status = translator.translate("Tested: {time}").format(
            time=format_datetime(proxy.last_tested_at, timezone_name)
        )
        if proxy.test_result and "succeeded" in proxy.test_result.lower():
            test_status += " ✓"
        elif proxy.test_result:
            test_status += " ✗"

    return ft.Container(
        padding=ft.Padding.all(14),
        border_radius=14,
        bgcolor=ft.Colors.SURFACE_CONTAINER_LOW,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Row(
                    spacing=10,
                    controls=[
                        ft.Container(
                            width=8,
                            height=8,
                            border_radius=4,
                            bgcolor=_proxy_status_color(proxy),
                        ),
                        ft.Icon(
                            ft.Icons.DNS_OUTLINED,
                            color=ft.Colors.PRIMARY,
                        ),
                        ft.Column(
                            spacing=1,
                            expand=True,
                            controls=[
                                ft.Text(
                                    proxy.name,
                                    size=15,
                                    weight=ft.FontWeight.W_600,
                                ),
                                ft.Text(
                                    f"{proxy.proxy_type.upper()}  ·  "
                                    f"{proxy.host}:{proxy.port}",
                                    size=12,
                                    color=ft.Colors.ON_SURFACE_VARIANT,
                                ),
                            ],
                        ),
                        ft.PopupMenuButton(
                            icon=ft.Icons.MORE_VERT,
                            items=[
                                ft.PopupMenuItem(
                                    content=translator.translate("Edit"),
                                    icon=ft.Icons.EDIT,
                                    on_click=edit,
                                ),
                                ft.PopupMenuItem(
                                    content=translator.translate("Delete"),
                                    icon=ft.Icons.DELETE,
                                    on_click=lambda _: _confirm_delete(
                                        page, translator, proxy, on_delete
                                    ),
                                ),
                            ],
                        ),
                    ],
                ),
                ft.Row(
                    spacing=6,
                    controls=[
                        assignment_picker,
                        ft.IconButton(
                            icon=ft.Icons.LINK,
                            tooltip=translator.translate("Assign proxy to session"),
                            disabled=not profiles,
                            on_click=assign,
                        ),
                        ft.IconButton(
                            icon=ft.Icons.SPEED,
                            tooltip=translator.translate("Test"),
                            on_click=lambda _: on_test(proxy.id),
                        ),
                        ft.Text(
                            test_status,
                            size=11,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ],
                ),
            ],
        ),
    )


def _build_assignment_row(
    translator: Translator,
    assignment: ProfileProxyAssignment,
    proxy_map: dict[int, ProxyRecord],
    profiles: Sequence[ProfileRecord],
    on_remove: Callable,
) -> ft.Control:
    """Build a row for a proxy assignment."""

    proxy = proxy_map.get(assignment.proxy_id)
    profile = next((p for p in profiles if p.id == assignment.profile_id), None)

    desktop_profile = (
        profile is not None and profile.source_type == PROFILE_SOURCE_TDATA
    )
    applied_status = translator.translate(
        "Proxy assigned" if desktop_profile else "Telethon only"
    )
    applied_color = ft.Colors.ON_SURFACE_VARIANT

    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        border=ft.Border(bottom=ft.BorderSide(1, ft.Colors.OUTLINE_VARIANT)),
        content=ft.Row(
            spacing=12,
            controls=[
                ft.Icon(
                    ft.Icons.LINK,
                    color=ft.Colors.PRIMARY,
                ),
                ft.Column(
                    spacing=2,
                    expand=True,
                    controls=[
                        ft.Text(
                            (
                                f"{profile.display_name if profile else 'Unknown'} → "
                                f"{proxy.name if proxy else 'Unknown'}"
                            ),
                            size=13,
                            weight=ft.FontWeight.W_500,
                        ),
                        ft.Text(
                            (
                                f"{proxy.proxy_type.upper()}://{proxy.host}:{proxy.port}"
                                if proxy
                                else ""
                            ),
                            size=11,
                            color=ft.Colors.ON_SURFACE_VARIANT,
                        ),
                    ],
                ),
                ft.Container(
                    padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                    border_radius=12,
                    bgcolor=applied_color + "20",
                    content=ft.Text(
                        applied_status,
                        size=11,
                        color=applied_color,
                        weight=ft.FontWeight.W_500,
                    ),
                ),
                ft.IconButton(
                    icon=ft.Icons.LINK_OFF,
                    tooltip=translator.translate("Remove assignment"),
                    on_click=lambda _: on_remove(assignment.profile_id),
                    icon_size=18,
                ),
            ],
        ),
    )


def _show_edit_dialog(
    page: ft.Page,
    translator: Translator,
    proxy: ProxyRecord,
    on_edit: Callable[[int, str, str, str, int, str | None, str | None, bool], bool],
) -> None:
    """Edit a proxy in a focused modal."""

    def save(
        name: str,
        proxy_type: str,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        rdns: bool,
    ) -> bool:
        if not on_edit(
            proxy.id,
            name,
            proxy_type,
            host,
            port,
            username,
            password,
            rdns,
        ):
            return False
        page.pop_dialog()
        return True

    form = _ProxyForm(translator, save, proxy)
    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(translator.translate("Edit Proxy")),
            content=ft.Container(width=520, content=form),
            actions=[
                ft.TextButton(
                    translator.translate("Cancel"),
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.FilledButton(
                    translator.translate("Update"),
                    on_click=form._submit,
                ),
            ],
        )
    )


def _confirm_delete(
    page: ft.Page,
    translator: Translator,
    proxy: ProxyRecord,
    on_delete: Callable[[int], None],
) -> None:
    """Require confirmation before deleting a proxy definition."""

    def delete(_: ft.ControlEvent) -> None:
        page.pop_dialog()
        on_delete(proxy.id)

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(translator.translate("Delete proxy?")),
            content=ft.Text(
                translator.translate("This also removes its saved session assignments.")
            ),
            actions=[
                ft.TextButton(
                    translator.translate("Cancel"),
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.FilledButton(
                    translator.translate("Delete"),
                    on_click=delete,
                ),
            ],
        )
    )
