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
# WIP: initial draft implementation
