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


@pytest.mark.parametrize(
    ("tested_at", "test_result", "expected_color"),
    [
        (None, None, ft.Colors.GREY),
        (
            datetime.now(timezone.utc),
            "Proxy test failed: ConnectionError",
            ft.Colors.RED,
        ),
        (
            datetime.now(timezone.utc),
            "Proxy connection to api.telegram.org:443 succeeded.",
            ft.Colors.GREEN,
        ),
    ],
)
def test_proxy_indicator_reflects_latest_test_result(
    tested_at: datetime | None,
    test_result: str | None,
    expected_color: str,
) -> None:
    """Show connectivity from the latest test, not the proxy's enabled flag."""
    proxy = ProxyRecord(
        id=1,
        name="Test proxy",
        proxy_type="socks5",
        host="127.0.0.1",
        port=1080,
        is_active=True,
        last_tested_at=tested_at,
        test_result=test_result,
    )

    assert _proxy_status_color(proxy) == expected_color


def test_proxy_form_accepts_empty_optional_credentials() -> None:
    """Editing a proxy with redacted optional credentials does not crash."""
    submitted: list[tuple[object, ...]] = []
    form = _ProxyForm(
        Translator("en"),
        lambda *values: submitted.append(values) or True,
        ProxyRecord(
            id=1,
            name="Test proxy",
            proxy_type="socks5",
            host="127.0.0.1",
            port=1080,
            username=None,
            password=None,
        ),
    )

    form._submit(None)

    assert len(submitted) == 1
    assert submitted[0][0:4] == ("Test proxy", "socks5", "127.0.0.1", 1080)
    assert submitted[0][4:6] == (None, None)


def test_edit_proxy_dialog_prefills_saved_credentials() -> None:
    """Load credentials only when requested and prefill the edit form."""
    proxy = ProxyRecord(
        id=1,
        name="Test proxy",
        proxy_type="socks5",
        host="127.0.0.1",
        port=1080,
        username="saved-user",
        password="saved-password",
    )
    page = Mock(spec=ft.Page)
    get_proxy = Mock(return_value=proxy)
    row = _build_proxy_row(
        page,
        Translator("en"),
        ProxyRecord(
            id=proxy.id,
            name=proxy.name,
            proxy_type=proxy.proxy_type,
            host=proxy.host,
            port=proxy.port,
            username=None,
            password=None,
        ),
        {},
        [],
        lambda *_: True,
        get_proxy,
        lambda *_: None,
        lambda *_: None,
        lambda *_: None,
    )

    edit_item = row.content.controls[0].controls[-1].items[0]
    edit_item.on_click(None)

    get_proxy.assert_called_once_with(proxy.id)
    dialog = page.show_dialog.call_args.args[0]
    form = dialog.content.content
    assert isinstance(form, _ProxyForm)
    assert form.username_field.value == "saved-user"
    assert form.password_field.value == "saved-password"
