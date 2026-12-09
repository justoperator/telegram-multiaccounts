"""SQLite engine and context-managed session factory."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from tdmanager.database.base import Base
from tdmanager.database.models import (
    AccountRecord,
    ProfileProxyAssignment,
    ProfileRecord,
    ProxyRecord,
)


class Database:
    """Own a SQLite engine and create short-lived ORM sessions."""

    def __init__(self, path: Path) -> None:
        """Create the database file and initialize the current schema."""
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine: Engine = create_engine(
            URL.create("sqlite", database=str(path)),
        )
        self._session_factory = sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )
        self._migrate_account_uniqueness()
        self._migrate_profile_source_type()
        Base.metadata.create_all(self.engine)
        required_tables = {
            ProfileRecord.__tablename__,
            AccountRecord.__tablename__,
            ProxyRecord.__tablename__,
            ProfileProxyAssignment.__tablename__,
        }
        missing = required_tables - set(Base.metadata.tables.keys())
        if missing:
            raise RuntimeError(f"Database models not loaded: {missing}")

    def _migrate_account_uniqueness(self) -> None:
        """Replace global Telegram ID uniqueness with profile-scoped uniqueness."""
        with self.engine.begin() as connection:
            table_exists = connection.exec_driver_sql(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'accounts'"
            ).scalar_one_or_none()
            if not table_exists:
                return

            indexes = connection.exec_driver_sql(
                'PRAGMA index_list("accounts")'
            ).fetchall()
            explicit_indexes: list[str] = []
            has_global_telegram_id = False
            for index in indexes:
                index_name = index[1]
                if not index_name.startswith("sqlite_autoindex"):
                    explicit_indexes.append(index_name)
                escaped_name = index_name.replace('"', '""')
                columns = [
                    item[2]
                    for item in connection.exec_driver_sql(
                        f'PRAGMA index_info("{escaped_name}")'
                    ).fetchall()
                ]
                if bool(index[2]) and columns == ["telegram_id"]:
                    has_global_telegram_id = True

            if not has_global_telegram_id:
                return

            for index_name in explicit_indexes:
                escaped_name = index_name.replace('"', '""')
                connection.exec_driver_sql(f'DROP INDEX "{escaped_name}"')

            connection.exec_driver_sql(
                'ALTER TABLE "accounts" RENAME TO "accounts_legacy"'
            )
            AccountRecord.__table__.create(connection)
            columns = ", ".join(
                f'"{column.name}"' for column in AccountRecord.__table__.columns
            )
            connection.exec_driver_sql(
                f"INSERT INTO accounts ({columns}) "
                f"SELECT {columns} FROM accounts_legacy"
            )
            connection.exec_driver_sql('DROP TABLE "accounts_legacy"')

    def _migrate_profile_source_type(self) -> None:
        """Mark existing profiles as TData-backed before adding session sources."""
        with self.engine.begin() as connection:
            table_exists = connection.exec_driver_sql(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'profiles'"
            ).scalar_one_or_none()
            if not table_exists:
                return

            columns = {
                row[1]
                for row in connection.exec_driver_sql(
                    'PRAGMA table_info("profiles")'
                ).fetchall()
            }
            if "source_type" not in columns:
                connection.exec_driver_sql(
                    "ALTER TABLE profiles ADD COLUMN source_type "
                    "VARCHAR(32) NOT NULL DEFAULT 'tdata'"
                )

    @contextmanager
    def session(self) -> Generator[Session, None, None]:
        """Yield a session that is closed when the context exits."""
        with self._session_factory() as session:
            yield session
