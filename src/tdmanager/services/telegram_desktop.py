"""Safe registration and process launching for Telegram Desktop profiles."""

import subprocess
from pathlib import Path
from subprocess import Popen

from tdmanager.database.models import PROFILE_SOURCE_TDATA, ProfileRecord
from tdmanager.database.repositories import ProfileRepository
from tdmanager.services.telegram_proxy_bridge import (
    ProxyConfig,
    TelegramDesktopProxyBridge,
)

TDATA_KEY_FILES = ("key_data", "key_datas")


class TelegramDesktopService:
    """Register existing profile paths and launch Telegram Desktop."""

    def __init__(
        self,
        profiles: ProfileRepository,
        executable_path: str | None,
    ) -> None:
        """Create a service using the profile repository and executable path."""
        self._profiles = profiles
        self._executable_path = executable_path
        self._processes: dict[int, Popen[bytes]] = {}
        self._proxy_bridges: dict[int, TelegramDesktopProxyBridge] = {}

    def list_profiles(self) -> list[ProfileRecord]:
        """Return registered profile metadata."""
        return self._profiles.list_profiles()

    def set_executable_path(self, executable_path: str | None) -> None:
        """Set a valid Telegram Desktop executable path for future launches."""
        if executable_path is None:
            self._executable_path = None
            return
        path = Path(executable_path).expanduser()
        if not path.is_file() or path.name.casefold() != "telegram.exe":
            raise ValueError("The Telegram Desktop executable path is not a file.")
        self._executable_path = str(path.resolve())
