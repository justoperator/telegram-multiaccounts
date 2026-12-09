"""Tests for profile action availability and guidance."""

import flet as ft

from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    PROFILE_SOURCE_TELETHON,
    ProfileRecord,
)
from tdmanager.i18n.translator import Translator
from tdmanager.ui.pages.home import _profile_row


def test_telethon_profile_explains_desktop_launch_limit() -> None:
    """Do not show a dead launch action for phone-login sessions."""
    row = _profile_row(
        Translator("en"),
        ProfileRecord(
            id=1,
            display_name="Phone login",
            storage_path="profile",
            source_type=PROFILE_SOURCE_TELETHON,
        ),
        (1, "Proxy"),
        lambda _: None,
        lambda _: None,
        lambda *_: None,
        lambda _: None,
        lambda _: None,
        False,
    )
    row_controls = row.content.controls
    details = row_controls[1].controls
    detail_text = [control.value for control in details if isinstance(control, ft.Text)]
    action_icons = [
        control.icon for control in row_controls if isinstance(control, ft.IconButton)
    ]

    assert (
        "Phone login creates a Telethon session. To launch in Telegram Desktop, "
        "import a TData profile."
    ) in detail_text
    assert "Proxy configured: Proxy (Telethon only)" in detail_text
    assert ft.Icons.PLAY_ARROW not in action_icons


def test_converted_tdata_profile_has_enabled_launch_action() -> None:
    """Expose Telegram Desktop launch after a session becomes TData."""
    row = _profile_row(
        Translator("en"),
        ProfileRecord(
            id=1,
            display_name="Converted profile",
            storage_path="profile",
            source_type=PROFILE_SOURCE_TDATA,
        ),
        (1, ""),
        lambda _: None,
        lambda _: None,
        lambda *_: None,
        lambda _: None,
        lambda _: None,
        False,
    )
    launch_button = next(
        control
        for control in row.content.controls
        if isinstance(control, ft.IconButton) and control.icon == ft.Icons.PLAY_ARROW
    )

    assert launch_button.disabled is False
