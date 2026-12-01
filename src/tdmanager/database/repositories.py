"""Persistence operations for profiles, accounts, proxies, and assignments."""

from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import delete, func, select

from tdmanager.database.engine import Database
from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    PROFILE_SOURCE_TELETHON,
    AccountRecord,
    ProfileProxyAssignment,
    ProfileRecord,
    ProxyRecord,
)


class ProfileRepository:
    """Persist registered profile metadata without reading profile credentials.

    Removing a record also deletes its account metadata and proxy assignment, but
    deliberately leaves the profile directory on disk.
    """

    def __init__(self, database: Database) -> None:
        """Create a repository backed by the application database."""
        self._database = database

    def list_profiles(self) -> Sequence[ProfileRecord]:
        """Return all registered profiles ordered by their display names.

        Returns:
            Profile records in ascending display-name order.
        """
        with self._database.session() as session:
            return list(
                session.scalars(
                    select(ProfileRecord).order_by(ProfileRecord.display_name)
                )
            )

    def get_profile(self, profile_id: int) -> ProfileRecord | None:
        """Look up one profile by its database ID.

        Args:
            profile_id: Database ID of the profile.

        Returns:
            The matching record, or ``None`` if it is not registered.
        """
        with self._database.session() as session:
            return session.get(ProfileRecord, profile_id)

    def add_profile(
        self,
        display_name: str,
        storage_path: str,
        source_type: str = PROFILE_SOURCE_TDATA,
    ) -> ProfileRecord:
        """Register a profile directory without copying or validating its files.

        Args:
            display_name: User-facing profile name.
            storage_path: Path to the profile's stored files.
            source_type: Backing format, either TData or a Telethon session.

        Returns:
            The newly persisted profile record.

        Raises:
            ValueError: If ``source_type`` is not supported.
        """
        if source_type not in {PROFILE_SOURCE_TDATA, PROFILE_SOURCE_TELETHON}:
            raise ValueError(f"Unsupported profile source type: {source_type}")
        record = ProfileRecord(
            display_name=display_name,
            storage_path=storage_path,
            source_type=source_type,
        )
        with self._database.session() as session:
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def rename_profile(self, profile_id: int, display_name: str) -> None:
        """Change the display name for a registered profile.

        Args:
            profile_id: Database ID of the profile.
            display_name: Replacement display name.

        Raises:
            LookupError: If the profile is not registered.
        """
        with self._database.session() as session:
            record = session.get(ProfileRecord, profile_id)
            if record is None:
                raise LookupError("The profile is not registered.")
            record.display_name = display_name
            session.commit()

    def update_source_type(self, profile_id: int, source_type: str) -> None:
        """Update a profile's backing format after a successful conversion.

        Args:
            profile_id: Database ID of the profile.
            source_type: Supported profile format to record.

        Raises:
            LookupError: If the profile is not registered.
            ValueError: If ``source_type`` is unsupported.
        """
        if source_type not in {PROFILE_SOURCE_TDATA, PROFILE_SOURCE_TELETHON}:
            raise ValueError(f"Unsupported profile source type: {source_type}")
        with self._database.session() as session:
            record = session.get(ProfileRecord, profile_id)
            if record is None:
                raise LookupError("The profile is not registered.")
            record.source_type = source_type
            session.commit()

    def remove_profile(self, profile_id: int) -> None:
        """Unregister a profile and remove its associated database metadata.

        This deletes account records and the profile's proxy assignment as well
        as the profile record. It does not delete the profile directory or files.

        Args:
            profile_id: Database ID of the profile to unregister.

        Raises:
            LookupError: If the profile is not registered.
        """
        with self._database.session() as session:
            record = session.get(ProfileRecord, profile_id)
            if record is None:
                raise LookupError("The profile is not registered.")
            session.execute(
                delete(AccountRecord).where(AccountRecord.profile_id == profile_id)
            )
            session.execute(
                delete(ProfileProxyAssignment).where(
                    ProfileProxyAssignment.profile_id == profile_id
                )
            )
            session.delete(record)
            session.commit()

    def get_profile_by_path(self, storage_path: str) -> ProfileRecord | None:
        """Look up a profile using its exact stored directory path.

        Args:
            storage_path: Path recorded for the profile.

        Returns:
            The matching record, or ``None`` if no path matches.
        """
        with self._database.session() as session:
            return session.scalar(
                select(ProfileRecord).where(ProfileRecord.storage_path == storage_path)
            )


class AccountRepository:
    """Persist and search account metadata associated with profiles.

    Records contain identifiers and user-visible account details, not Telegram
    authorization keys or session contents.
    """

    def __init__(self, database: Database) -> None:
        """Create a repository backed by the application database."""
        self._database = database

    def list_accounts(self, profile_id: int | None = None) -> Sequence[AccountRecord]:
        """Return account records, optionally limited to one profile.

        Args:
            profile_id: Optional database ID of the owning profile.

        Returns:
            Matching account records ordered by first name.
        """
        with self._database.session() as session:
            query = select(AccountRecord).order_by(AccountRecord.first_name)
            if profile_id is not None:
                query = query.where(AccountRecord.profile_id == profile_id)
            return list(session.scalars(query))

    def get_account(self, account_id: int) -> AccountRecord | None:
        """Look up one account by its database ID.

        Args:
            account_id: Database ID of the account.

        Returns:
            The matching record, or ``None`` if it does not exist.
        """
        with self._database.session() as session:
            return session.get(AccountRecord, account_id)

    def get_account_by_telegram_id(
        self,
        telegram_id: int,
        profile_id: int | None = None,
    ) -> AccountRecord | None:
        """Look up an account by Telegram ID, optionally within one profile.

        Args:
            telegram_id: Telegram's numeric user ID.
            profile_id: Optional profile ID used to narrow the lookup.

        Returns:
            The first matching record, or ``None`` if there is no match.
        """
        with self._database.session() as session:
            query = (
                select(AccountRecord)
                .where(AccountRecord.telegram_id == telegram_id)
                .order_by(AccountRecord.id)
            )
            if profile_id is not None:
                query = query.where(AccountRecord.profile_id == profile_id)
            return session.scalars(query).first()

    def upsert_account(self, account: AccountRecord) -> AccountRecord:
        """Insert or update an account using its database or Telegram identity.

        If the input has an ID, that record is updated; otherwise an existing
        record with the same profile and Telegram ID is updated when present.

        Args:
            account: Account metadata to persist.

        Returns:
            The saved account record, including its database ID.
        """
        with self._database.session() as session:
            existing = session.get(AccountRecord, account.id) if account.id else None
            if existing is None:
                existing = session.scalar(
                    select(AccountRecord).where(
                        AccountRecord.profile_id == account.profile_id,
                        AccountRecord.telegram_id == account.telegram_id,
                    )
                )
            if existing:
                existing.first_name = account.first_name
                existing.last_name = account.last_name
                existing.username = account.username
                existing.phone_number = account.phone_number
                existing.avatar_path = account.avatar_path
                existing.status = account.status
                existing.last_checked_at = account.last_checked_at
                session.commit()
                session.refresh(existing)
                return existing
            else:
                session.add(account)
                session.commit()
                session.refresh(account)
                return account

    def delete_accounts_for_profile(self, profile_id: int) -> int:
        """Delete all stored account metadata for one profile.

        Args:
            profile_id: Database ID of the profile.

        Returns:
            The number of account records removed.
        """
        with self._database.session() as session:
            result = session.execute(
                select(AccountRecord).where(AccountRecord.profile_id == profile_id)
            )
            accounts = list(result.scalars())
            for account in accounts:
                session.delete(account)
            session.commit()
            return len(accounts)

    def search_accounts(
        self,
        query: str,
        profile_id: int | None = None,
    ) -> Sequence[AccountRecord]:
        """Search account names, username, phone number, and Telegram ID.

        Matching is case-insensitive. An optional profile ID limits the search
        to accounts belonging to one profile.

        Args:
            query: Text to match against stored account fields.
            profile_id: Optional profile ID to restrict the result set.

        Returns:
            Account records matching the query.
        """
        with self._database.session() as session:
            search_term = f"%{query.lower()}%"
            stmt = select(AccountRecord).where(
                func.lower(AccountRecord.first_name).like(search_term)
                | func.lower(AccountRecord.last_name).like(search_term)
                | func.lower(AccountRecord.username).like(search_term)
                | func.lower(AccountRecord.phone_number).like(search_term)
                | AccountRecord.telegram_id.like(search_term)
            )
            if profile_id is not None:
                stmt = stmt.where(AccountRecord.profile_id == profile_id)
            return list(session.scalars(stmt))


class ProxyRepository:
    """Persist proxy definitions and the outcome of connectivity tests.

    Credential protection and disclosure are handled by ``ProxyService``; this
    repository provides database persistence for the supplied record values.
    """

    def __init__(self, database: Database) -> None:
        """Create a repository backed by the application database."""
        self._database = database

    def list_proxies(self, active_only: bool = False) -> Sequence[ProxyRecord]:
        """Return proxy records ordered by name.

        Args:
            active_only: If true, omit disabled proxies.

        Returns:
            Matching proxy records.
        """
        with self._database.session() as session:
            query = select(ProxyRecord).order_by(ProxyRecord.name)
            if active_only:
                query = query.where(ProxyRecord.is_active)
            return list(session.scalars(query))

    def get_proxy(self, proxy_id: int) -> ProxyRecord | None:
        """Look up one proxy by its database ID.

        Args:
            proxy_id: Database ID of the proxy.

        Returns:
            The matching record, or ``None`` if it does not exist.
        """
        with self._database.session() as session:
            return session.get(ProxyRecord, proxy_id)

    def add_proxy(
        self,
        name: str,
        proxy_type: str,
        host: str,
        port: int,
        username: str | None = None,
        password: str | None = None,
        rdns: bool = True,
    ) -> ProxyRecord:
        """Persist a proxy record.

        Args:
            name: User-facing name.
            proxy_type: Protocol identifier.
            host: Proxy server host name or IP address.
            port: Proxy server port.
            username: Optional already-protected username.
            password: Optional already-protected password.
            rdns: Whether SOCKS DNS resolution is remote.

        Returns:
            The newly persisted proxy record.
        """
        record = ProxyRecord(
            name=name,
            proxy_type=proxy_type,
            host=host,
            port=port,
            username=username,
            password=password,
            rdns=rdns,
        )
        with self._database.session() as session:
            session.add(record)
            session.commit()
            session.refresh(record)
            return record

    def update_proxy(
        self,
        proxy_id: int,
        name: str | None = None,
        proxy_type: str | None = None,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        rdns: bool | None = None,
        is_active: bool | None = None,
    ) -> ProxyRecord | None:
        """Update the provided fields of a proxy record.

        Args:
            proxy_id: Database ID of the proxy to update.
            name: Optional replacement name.
            proxy_type: Optional replacement protocol identifier.
            host: Optional replacement host.
            port: Optional replacement port.
            username: Optional replacement protected username.
            password: Optional replacement protected password.
            rdns: Optional remote-DNS setting.
            is_active: Optional enabled state.

        Returns:
            The updated record, or ``None`` if the proxy does not exist.
        """
        with self._database.session() as session:
            record = session.get(ProxyRecord, proxy_id)
            if record is None:
                return None
            if name is not None:
                record.name = name
            if proxy_type is not None:
                record.proxy_type = proxy_type
            if host is not None:
                record.host = host
            if port is not None:
                record.port = port
            if username is not None:
                record.username = username
            if password is not None:
                record.password = password
            if rdns is not None:
                record.rdns = rdns
            if is_active is not None:
                record.is_active = is_active
            session.commit()
            session.refresh(record)
            return record
