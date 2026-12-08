"""Tests for global account search normalization."""

from pathlib import Path

from tdmanager.database.engine import Database
from tdmanager.database.models import AccountRecord
from tdmanager.database.repositories import AccountRepository
from tdmanager.services.search_service import SearchService


def test_search_matches_names_username_id_and_normalized_phone(
    tmp_path: Path,
) -> None:
    """Search all saved accounts, including normalized phone and @username."""
    repository = AccountRepository(Database(tmp_path / "database.sqlite"))
    repository.upsert_account(
        AccountRecord(
            profile_id=1,
            telegram_id=123456,
            first_name="Ada",
            last_name="Lovelace",
            username="AdaL",
            phone_number="+1 (202) 555-0101",
            status="Unknown",
        )
    )
    repository.upsert_account(
        AccountRecord(
            profile_id=2,
            telegram_id=654321,
            first_name="Grace",
            last_name="Hopper",
            username="GraceH",
            phone_number="+44 20 7946 0958",
            status="Unknown",
        )
    )
    search = SearchService(repository)

    assert [account.telegram_id for account in search.search("Ada Lovelace")] == [
        123456
    ]
    assert [account.telegram_id for account in search.search("ada")] == [123456]
    assert [account.telegram_id for account in search.search("@ADAL")] == [123456]
    assert [account.telegram_id for account in search.search("2025550101")] == [123456]
    assert [account.telegram_id for account in search.search("654321")] == [654321]
    assert [account.telegram_id for account in search.search("grace hopper")] == [
        654321
    ]


def test_search_can_be_scoped_without_changing_global_default(
    tmp_path: Path,
) -> None:
    """Keep global search as the default and allow an optional profile filter."""
    repository = AccountRepository(Database(tmp_path / "database.sqlite"))
    for profile_id, telegram_id in ((1, 101), (2, 102)):
        repository.upsert_account(
            AccountRecord(
                profile_id=profile_id,
                telegram_id=telegram_id,
                username="same",
                status="Unknown",
            )
        )
    search = SearchService(repository)

    assert len(search.search("@same")) == 2
    assert [account.telegram_id for account in search.search("same", profile_id=2)] == [
        102
    ]
