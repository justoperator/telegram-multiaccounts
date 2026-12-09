"""Tests for account metadata derived from synthetic TDesktop accounts."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tdmanager.services.account_service import AccountService


def create_service() -> AccountService:
    """Create the service without opening a database or Telegram session."""
    return AccountService(Mock(), Mock())


def test_account_record_uses_opentele_user_id_and_unknown_status() -> None:
    """Use the installed opentele2 UserId field without inferring authorization."""
    account = SimpleNamespace(UserId=123456)

    record = create_service()._create_account_record(7, account)

    assert record.profile_id == 7
    assert record.telegram_id == 123456
    assert record.status == "Unknown"
    assert record.username is None


def test_account_record_rejects_missing_telegram_id() -> None:
    """Do not persist account entries without a usable Telegram ID."""
    with pytest.raises(ValueError, match="Telegram ID"):
        create_service()._create_account_record(7, SimpleNamespace(UserId=0))
