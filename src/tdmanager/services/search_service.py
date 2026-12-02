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
# FIXME: verify edge cases
# DEBUG: temporary check
