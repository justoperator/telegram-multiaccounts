"""Global account search service."""

import re
from collections.abc import Sequence

from tdmanager.database.models import AccountRecord
from tdmanager.database.repositories import AccountRepository


class SearchService:
    """Global search across all account fields."""

    def __init__(self, account_repo: AccountRepository) -> None:
        """Create a search service with the account repository."""
        self._account_repo = account_repo

    @staticmethod
    def normalize_phone(phone: str) -> str:
        """Normalize phone number by removing all non-digit characters."""
        return re.sub(r"\D", "", phone)

    @staticmethod
    def normalize_username(username: str) -> str:
        """Normalize username by removing leading @ and lowercasing."""
        return username.lstrip("@").lower()

    def search(
        self,
        query: str,
        profile_id: int | None = None,
    ) -> Sequence[AccountRecord]:
        """
        Search accounts across all fields.

        Searches: first_name, last_name, combined name, username, phone, telegram_id
        Case-insensitive, supports @ prefix for usernames, normalizes phone punctuation.
        """
        if not query or not query.strip():
            return []

        normalized_query = query.strip().casefold().lstrip("@")
        normalized_phone = self.normalize_phone(query)
        accounts = self._account_repo.list_accounts(profile_id)

        def matches(account: AccountRecord) -> bool:
            """Match text fields and normalized phone digits."""
            name = " ".join(
                value for value in (account.first_name, account.last_name) if value
            )
            text_fields = (
                account.first_name,
                account.last_name,
                name,
                account.username,
                str(account.telegram_id),
            )
            if any(
                normalized_query in value.casefold() for value in text_fields if value
            ):
                return True

            stored_phone = self.normalize_phone(account.phone_number or "")
            return bool(normalized_phone and normalized_phone in stored_phone)

        return [account for account in accounts if matches(account)]


def create_search_service(account_repo: AccountRepository) -> SearchService:
    """Factory function to create a search service."""
    return SearchService(account_repo)
