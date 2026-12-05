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
