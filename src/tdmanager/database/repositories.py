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
