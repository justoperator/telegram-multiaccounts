"""Home tabs for registered sessions and globally searchable accounts."""

from collections.abc import Awaitable, Callable, Mapping, Sequence

import flet as ft

from tdmanager.database.models import PROFILE_SOURCE_TDATA, ProfileRecord
from tdmanager.i18n.translator import Translator


def build_home_page(
    page: ft.Page,
    translator: Translator,
    profiles: Sequence[ProfileRecord],
    accounts_view: ft.Control,
    selected_tab: int,
    profile_summaries: Mapping[int, tuple[int | None, str]],
    on_tab_change: Callable[[int], None],
    on_add: Callable[[str], None],
    on_launch: Callable[[int], None],
    on_remove: Callable[[int], None],
    on_rename: Callable[[int, str], None],
    on_pick_folder: Callable[[ft.TextField], Awaitable[None]],
    on_pick_import: Callable[[], Awaitable[None]],
    on_export: Callable[[int], None],
    on_merge: Callable[[list[int], str], Awaitable[None]],
    on_split: Callable[[int], None],
    status: str,
    is_running: Callable[[int], bool],
    on_extract: Callable[[int], None],
    on_pick_session: Callable[[], Awaitable[None]],
    on_phone_login: Callable[[], None],
) -> ft.Control:
    """Build the Home screen with Sessions and Accounts tabs."""
    tdata_profiles = [
        profile for profile in profiles if profile.source_type == PROFILE_SOURCE_TDATA
    ]
    sessions = _build_sessions(
        translator,
        profiles,
        profile_summaries,
        on_add,
        on_launch,
        on_remove,
        on_rename,
        on_pick_folder,
        on_pick_import,
        on_export,
        on_extract,
        on_merge=lambda _: _show_merge_dialog(
            page, translator, tdata_profiles, profile_summaries, on_merge
        ),
        on_split=lambda _: _show_split_dialog(
            page, translator, tdata_profiles, on_split
        ),
        on_pick_session=on_pick_session,
        on_phone_login=on_phone_login,
        status=status,
        is_running=is_running,
    )
    return ft.Tabs(
        length=2,
        selected_index=selected_tab,
        animation_duration=180,
        on_change=lambda event: on_tab_change(event.control.selected_index),
        content=ft.Column(
            expand=True,
            spacing=8,
            controls=[
                ft.TabBar(
                    tabs=[
                        ft.Tab(label=translator.translate("Sessions")),
                        ft.Tab(label=translator.translate("Accounts")),
                    ]
                ),
                ft.TabBarView(
                    expand=True,
                    controls=[sessions, accounts_view],
                ),
            ],
        ),
    )


def _build_sessions(
    translator: Translator,
    profiles: Sequence[ProfileRecord],
    profile_summaries: Mapping[int, tuple[int | None, str]],
    on_add: Callable[[str], None],
    on_launch: Callable[[int], None],
    on_remove: Callable[[int], None],
    on_rename: Callable[[int, str], None],
    on_pick_folder: Callable[[ft.TextField], Awaitable[None]],
    on_pick_import: Callable[[], Awaitable[None]],
    on_export: Callable[[int], None],
    on_extract: Callable[[int], None],
    on_merge: Callable[[Sequence[ProfileRecord]], None],
    on_split: Callable[[Sequence[ProfileRecord]], None],
    on_pick_session: Callable[[], Awaitable[None]],
    on_phone_login: Callable[[], None],
    status: str,
    is_running: Callable[[int], bool],
) -> ft.Control:
    path_field = ft.TextField(
        label=translator.translate("Profile folder"),
        hint_text=translator.translate("Select a folder containing tdata"),
        dense=True,
        expand=True,
        on_submit=lambda event: submit_path(event.control.value),
    )

    def submit_path(value: str) -> None:
        if value and value.strip():
            on_add(value)
            path_field.value = ""

    tdata_profiles = [
        profile for profile in profiles if profile.source_type == PROFILE_SOURCE_TDATA
    ]
    actions = [
        ft.OutlinedButton(
            content=ft.Row(
                tight=True,
                spacing=6,
                controls=[
                    ft.Icon(ft.Icons.UPLOAD_FILE),
                    ft.Text(translator.translate("Import")),
                ],
            ),
            tooltip=translator.translate("Import TData profile from a ZIP archive"),
            on_click=lambda _: on_pick_import(),
        ),
        ft.OutlinedButton(
            content=ft.Row(
                tight=True,
                spacing=6,
                controls=[
                    ft.Icon(ft.Icons.DOWNLOAD_OUTLINED),
                    ft.Text(translator.translate("Import .session")),
                ],
            ),
            tooltip=translator.translate("Import Telethon session files"),
            on_click=lambda _: on_pick_session(),
        ),
        ft.OutlinedButton(
            content=ft.Row(
                tight=True,
                spacing=6,
                controls=[
                    ft.Icon(ft.Icons.PHONE_ANDROID),
                    ft.Text(translator.translate("Phone login")),
                ],
            ),
            on_click=lambda _: on_phone_login(),
        ),
        ft.OutlinedButton(
            content=ft.Row(
                tight=True,
                spacing=6,
                controls=[
                    ft.Icon(ft.Icons.MERGE_TYPE),
                    ft.Text(translator.translate("Merge")),
                ],
            ),
            disabled=len(tdata_profiles) < 2,
            on_click=lambda _: on_merge(tdata_profiles),
        ),
        ft.OutlinedButton(
            content=ft.Row(
                tight=True,
                spacing=6,
                controls=[
                    ft.Icon(ft.Icons.CALL_SPLIT),
                    ft.Text(translator.translate("Split")),
                ],
            ),
            disabled=not tdata_profiles,
            on_click=lambda _: on_split(tdata_profiles),
        ),
    ]

    controls: list[ft.Control] = [
        ft.Row(
            spacing=8,
            controls=[
                path_field,
                ft.IconButton(
                    icon=ft.Icons.FOLDER_OPEN_OUTLINED,
                    tooltip=translator.translate("Browse"),
                    on_click=lambda _: on_pick_folder(path_field),
                ),
                ft.FilledButton(
                    content=ft.Icon(ft.Icons.ADD),
                    tooltip=translator.translate("Add existing session"),
                    on_click=lambda _: submit_path(path_field.value),
                ),
            ],
        ),
        ft.Text(
            translator.translate(
                "Authorization state is unknown until checked by a trusted method."
            ),
            size=11,
            color=ft.Colors.ON_SURFACE_VARIANT,
        ),
        ft.Row(spacing=8, wrap=True, controls=actions),
    ]
    if status:
        controls.append(ft.Text(status, size=12, color=ft.Colors.PRIMARY))
    if not profiles:
        controls.append(
            ft.Container(
                alignment=ft.Alignment.CENTER,
                expand=True,
                content=ft.Column(
                    alignment=ft.MainAxisAlignment.CENTER,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=8,
                    controls=[
                        ft.Icon(
                            ft.Icons.FOLDER_OPEN_OUTLINED,
                            color=ft.Colors.OUTLINE_VARIANT,
                            size=36,
                        ),
                        ft.Text(
                            translator.translate("No profiles imported yet"),
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                    ],
                ),
            )
        )
    else:
        controls.append(
            ft.ListView(
                expand=True,
                spacing=6,
                controls=[
                    _profile_row(
                        translator,
                        profile,
                        profile_summaries.get(profile.id, (None, "")),
                        on_launch,
                        on_remove,
                        on_rename,
                        on_export,
                        on_extract,
                        is_running(profile.id),
                    )
                    for profile in profiles
                ],
            )
        )
    return ft.Column(expand=True, spacing=10, controls=controls)


def _profile_row(
    translator: Translator,
    profile: ProfileRecord,
    summary: tuple[int | None, str],
    on_launch: Callable[[int], None],
    on_remove: Callable[[int], None],
    on_rename: Callable[[int, str], None],
    on_export: Callable[[int], None],
    on_extract: Callable[[int], None],
    running: bool,
) -> ft.Control:
    """Build a session row with explicit account and proxy summaries."""
    account_count, proxy_name = summary
    is_telethon = profile.source_type != PROFILE_SOURCE_TDATA
    source_label = translator.translate(
        "Telethon session" if is_telethon else "TData profile"
    )
    account_label = (
        translator.translate("Accounts: Unknown")
        if account_count is None
        else translator.translate("Accounts: {count}").format(count=account_count)
    )
    if proxy_name:
        proxy_label = (
            "Proxy configured: {name}"
            if not is_telethon
            else "Proxy configured: {name} (Telethon only)"
        )
        proxy_summary = translator.translate(proxy_label).format(name=proxy_name)
    else:
        proxy_summary = translator.translate("No proxy assigned")
    details = [
        ft.Text(
            f"{account_label} · {source_label}",
            size=11,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
    ]
    if is_telethon:
        details.append(
            ft.Text(
                translator.translate(
                    "Phone login creates a Telethon session. To launch in Telegram "
                    "Desktop, import a TData profile."
                ),
                size=11,
                color=ft.Colors.ON_SURFACE_VARIANT,
            )
        )
    details.append(
        ft.Text(
            proxy_summary,
            size=11,
            color=ft.Colors.ON_SURFACE_VARIANT,
        )
    )
    row_controls = [
        ft.Icon(
            ft.Icons.CHECK_CIRCLE_OUTLINE
            if running
            else ft.Icons.DESKTOP_WINDOWS_OUTLINED,
            color=ft.Colors.PRIMARY,
        ),
        ft.Column(
            expand=True,
            spacing=0,
            controls=[
                ft.TextField(
                    value=profile.display_name,
                    label=translator.translate("Session name"),
                    dense=True,
                    on_submit=lambda event: on_rename(profile.id, event.control.value),
                ),
                *details,
            ],
        ),
        ft.Text(
            translator.translate("Running")
            if running
            else translator.translate("Stopped"),
            size=11,
            color=ft.Colors.PRIMARY,
        ),
    ]
    if not is_telethon:
        row_controls.append(
            ft.IconButton(
                icon=ft.Icons.PLAY_ARROW,
                tooltip=translator.translate("Launch"),
                on_click=lambda _: on_launch(profile.id),
            )
        )
    row_controls.extend(
        [
            ft.IconButton(
                icon=ft.Icons.DOWNLOAD,
                tooltip=translator.translate(
                    "Export profile as metadata or a full sensitive archive"
                ),
                disabled=is_telethon,
                on_click=lambda _: on_export(profile.id),
            ),
            ft.IconButton(
                icon=ft.Icons.PERSON,
                tooltip=translator.translate(
                    "Read account IDs from the profile's TData files"
                ),
                disabled=is_telethon,
                on_click=lambda _: on_extract(profile.id),
            ),
            ft.IconButton(
                icon=ft.Icons.LINK_OFF,
                tooltip=translator.translate(
                    "Unlink profile from this app; keep files on disk"
                ),
                on_click=lambda _: on_remove(profile.id),
            ),
        ]
    )
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        border=ft.Border.all(1, ft.Colors.OUTLINE_VARIANT),
        border_radius=10,
        content=ft.Row(
            spacing=8,
            controls=row_controls,
        ),
    )


def _show_merge_dialog(
    page: ft.Page,
    translator: Translator,
    profiles: Sequence[ProfileRecord],
    profile_summaries: Mapping[int, tuple[int | None, str]],
    on_merge: Callable[[list[int], str], Awaitable[None]],
) -> None:
    """Select source sessions and a name for a merged session."""
    name = ft.TextField(
        label=translator.translate("Merged session name"),
        value=translator.translate("Merged session"),
        autofocus=True,
    )
    selections: list[ft.Checkbox] = []
    selection_status = ft.Text(
        translator.translate(
            "The merged session is limited to 3 accounts. Actual profile contents "
            "are checked again before merging."
        ),
        size=12,
        color=ft.Colors.ON_SURFACE_VARIANT,
    )

    def selection_changed(event: ft.ControlEvent) -> None:
        selected_count = sum(
            profile_summaries.get(int(control.data), (None, ""))[0] or 0
            for control in selections
            if control.value
        )
        if selected_count > 3:
            event.control.value = False
            selection_status.value = translator.translate(
                "You can merge at most 3 accounts."
            )
        else:
            selection_status.value = translator.translate(
                "Selected accounts: {count} of 3"
            ).format(count=selected_count)
        page.update()

    selections.extend(
        ft.Checkbox(
            label=(
                f"{profile.display_name}  ·  "
                f"{profile_summaries.get(profile.id, (None, ''))[0] or 0}"
            ),
            value=False,
            data=profile.id,
            on_change=selection_changed,
        )
        for profile in profiles
    )

    async def merge(_: ft.ControlEvent) -> None:
        profile_ids = [int(control.data) for control in selections if control.value]
        selected_count = sum(
            profile_summaries.get(profile_id, (None, ""))[0] or 0
            for profile_id in profile_ids
        )
        if len(profile_ids) < 2 or not name.value.strip():
            name.error_text = translator.translate(
                "Select at least two sessions and enter a name."
            )
            page.update()
            return
        if selected_count > 3:
            selection_status.value = translator.translate(
                "You can merge at most 3 accounts."
            )
            page.update()
            return
        page.pop_dialog()
        await on_merge(profile_ids, name.value.strip())

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(translator.translate("Merge sessions")),
            content=ft.Column(
                tight=True,
                scroll=ft.ScrollMode.AUTO,
                controls=[name, selection_status, *selections],
            ),
            actions=[
                ft.TextButton(
                    translator.translate("Cancel"),
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.FilledButton(
                    translator.translate("Merge"),
                    on_click=merge,
                ),
            ],
        )
    )


def _show_split_dialog(
    page: ft.Page,
    translator: Translator,
    profiles: Sequence[ProfileRecord],
    on_split: Callable[[int], None],
) -> None:
    """Choose one session to split into separate account sessions."""
    selected = ft.Dropdown(
        label=translator.translate("Session"),
        options=[
            ft.DropdownOption(key=str(profile.id), text=profile.display_name)
            for profile in profiles
        ],
    )

    def split(_: ft.ControlEvent) -> None:
        if not selected.value:
            selected.error_text = translator.translate("Select a session.")
            page.update()
            return
        page.pop_dialog()
        on_split(int(selected.value))

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(translator.translate("Split session")),
            content=selected,
            actions=[
                ft.TextButton(
                    translator.translate("Cancel"),
                    on_click=lambda _: page.pop_dialog(),
                ),
                ft.FilledButton(
                    translator.translate("Split"),
                    on_click=split,
                ),
            ],
        )
    )
