"""Application data paths."""

from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_path

APP_NAME = "Telegram Multiaccounts"
LEGACY_APP_NAME = "TDataManager"


@dataclass(frozen=True)
class AppPaths:
    """Paths for application-owned settings, database, and profiles."""

    data_directory: Path

    @classmethod
    def for_user(cls) -> "AppPaths":
        """Return paths rooted in the current user's local application data."""
        data_directory = Path(user_data_path(APP_NAME, appauthor=False))
        legacy_directory = Path(user_data_path(LEGACY_APP_NAME, appauthor=False))
        if legacy_directory.exists():
            return cls(legacy_directory)
        return cls(data_directory)

    @property
    def settings_file(self) -> Path:
        """Return the settings JSON path."""
        return self.data_directory / "settings.json"

    @property
    def database_file(self) -> Path:
        """Return the SQLite database path."""
        return self.data_directory / "database.sqlite"

    @property
    def profiles_directory(self) -> Path:
        """Return the managed Telegram profile storage path."""
        return self.data_directory / "profiles"

    def ensure_data_directory(self) -> None:
        """Create the application data directory if it does not exist."""
        self.data_directory.mkdir(parents=True, exist_ok=True)
