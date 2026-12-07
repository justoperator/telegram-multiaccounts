"""Tests for proxy assignment controls."""

from datetime import datetime, timezone
from unittest.mock import Mock

import flet as ft
import pytest

from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    ProfileProxyAssignment,
    ProfileRecord,
    ProxyRecord,
)
from tdmanager.i18n.translator import Translator
from tdmanager.ui.pages.proxies import (
    _build_assignment_row,
    _build_proxy_row,
    _proxy_status_color,
    _ProxyForm,
)


def test_assignment_row_uses_supported_unlink_icon() -> None:
    """Render the remove-assignment action with a supported Flet icon."""
    assignment = ProfileProxyAssignment(id=1, profile_id=1, proxy_id=2)
    proxy = ProxyRecord(
        id=2,
        name="Test proxy",
        proxy_type="socks5",
        host="127.0.0.1",
        port=1080,
    )
    profile = ProfileRecord(
        id=1,
        display_name="Test profile",
        storage_path="profile",
        source_type=PROFILE_SOURCE_TDATA,
    )

    removed_profiles = []
    row = _build_assignment_row(
        Translator("en"),
        assignment,
        {proxy.id: proxy},
        [profile],
        removed_profiles.append,
    )

    remove_button = row.content.controls[-1]
    status_text = row.content.controls[2].content
    assert isinstance(remove_button, ft.IconButton)
    assert remove_button.icon == ft.Icons.LINK_OFF
    assert isinstance(status_text, ft.Text)
    assert status_text.value == "Proxy assigned"
    remove_button.on_click(None)
    assert removed_profiles == [assignment.profile_id]
