"""Tests for account card rendering."""

import flet as ft

from tdmanager.database.models import AccountRecord
from tdmanager.i18n.translator import Translator
from tdmanager.ui.pages.accounts import _build_account_card, build_accounts_page


def test_account_avatar_uses_supported_flet_box_fit() -> None:
    """Render an avatar using Flet's current BoxFit enum."""
    account = AccountRecord(
        profile_id=1,
        telegram_id=123456,
        avatar_path="avatar.jpg",
        status="Unknown",
    )

    card = _build_account_card(Translator("en"), account, lambda _: None)
    avatar = card.content.content.controls[0].controls[0].content

    assert isinstance(avatar, ft.Image)
    assert avatar.fit is ft.BoxFit.COVER


def test_search_control_is_preserved_when_results_update() -> None:
    """Keep the same focused search field while refreshing account results."""
    page = build_accounts_page(
        Translator("en"),
        [],
        "alice",
        lambda _: None,
        lambda _: None,
        lambda _: None,
    )
    search_field = page.search_field
    page.update(
        [
            AccountRecord(
                profile_id=1,
                telegram_id=123456,
                username="alice",
                status="Unknown",
            )
        ]
    )

    assert page.search_field is search_field
    assert page.search_field.value == "alice"
    assert len(page.list_view.controls) == 1


def test_refresh_status_is_visible_without_replacing_search_controls() -> None:
    """Keep feedback and the search control stable during a refresh."""
    page = build_accounts_page(
        Translator("en"),
        [],
        "",
        lambda _: None,
        lambda _: None,
        lambda _: None,
    )
    search_field = page.search_field

    page.update([], refresh_status="Refreshing accounts...")

    assert page.search_field is search_field
    assert page.refresh_text.visible is True
    assert page.refresh_text.value == "Refreshing accounts..."
