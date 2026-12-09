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

    def register_profile(
        self,
        selected_path: str,
        display_name: str | None = None,
    ) -> ProfileRecord:
        """Register an existing Telegram profile without copying its files."""
        if not selected_path.strip():
            raise ValueError("Select a Telegram profile directory.")
        selected = Path(selected_path).expanduser()
        if not selected.exists():
            raise ValueError("The selected folder does not exist.")
        selected = selected.resolve()
        if not selected.is_dir():
            raise ValueError("Select a Telegram profile directory.")

        work_directory = (
            selected.parent if selected.name.casefold() == "tdata" else selected
        )
        tdata_directory = (
            selected if selected.name.casefold() == "tdata" else selected / "tdata"
        )
        if not tdata_directory.is_dir() or not any(
            (tdata_directory / key_file).is_file() for key_file in TDATA_KEY_FILES
        ):
            raise ValueError("The selected directory is not a Telegram profile.")

        name = (display_name or work_directory.name).strip()
        if not name:
            raise ValueError("A profile name is required.")
        work_directory_text = str(work_directory)
        if any(
            profile.storage_path == work_directory_text
            for profile in self._profiles.list_profiles()
        ):
            raise ValueError("This profile is already registered.")
        return self._profiles.add_profile(name, work_directory_text)

    def rename_profile(self, profile_id: int, display_name: str) -> None:
        """Rename a registered profile without changing its files."""
        name = display_name.strip()
        if not name:
            raise ValueError("A profile name is required.")
        self._profiles.rename_profile(profile_id, name)

    def remove_profile(self, profile_id: int) -> None:
        """Unregister a profile while preserving its on-disk files."""
        if self.is_running(profile_id):
            raise RuntimeError("Close Telegram Desktop before unlinking this session.")
        self._profiles.remove_profile(profile_id)

    def is_running(self, profile_id: int) -> bool:
        """Return whether this application still owns a live process."""
        process = self._processes.get(profile_id)
        if process is None:
            return False
        if process.poll() is not None:
            del self._processes[profile_id]
            bridge = self._proxy_bridges.pop(profile_id, None)
            if bridge is not None:
                bridge.close()
            return False
        return True

    def launch(
        self,
        profile: ProfileRecord,
        proxy_config: ProxyConfig | None = None,
    ) -> int:
        """Launch a profile, optionally routing Telegram Desktop through a bridge."""
        if profile.source_type != PROFILE_SOURCE_TDATA:
            raise ValueError(
                "Only Telegram Desktop TData profiles can be launched "
                "by Telegram Desktop."
            )
        if self.is_running(profile.id):
            raise RuntimeError("This profile is already running.")
        if not self._executable_path:
            raise ValueError("Set the Telegram Desktop executable path in Settings.")

        executable = Path(self._executable_path).expanduser()
        working_directory = Path(profile.storage_path)
        if not executable.exists():
            raise ValueError("The Telegram Desktop executable was not found.")
        if not working_directory.exists():
            raise ValueError("The registered profile directory no longer exists.")
        executable = executable.resolve()
        working_directory = working_directory.resolve()
        if not executable.is_file():
            raise ValueError("The Telegram Desktop executable path is not a file.")
        if not working_directory.is_dir():
            raise ValueError("The registered profile directory no longer exists.")

        bridge = (
            TelegramDesktopProxyBridge(proxy_config, profile.id)
            if proxy_config is not None
            else None
        )
        arguments = [str(executable), "-workdir", str(working_directory)]
        if bridge is not None:
            arguments.extend(["--", bridge.deep_link])
        try:
            process = subprocess.Popen(
                arguments,
                cwd=str(executable.parent),
                shell=False,
            )
        except (OSError, ValueError):
            if bridge is not None:
                bridge.close()
            raise
        self._processes[profile.id] = process
        if bridge is not None:
            self._proxy_bridges[profile.id] = bridge
        return process.pid

    def close(self) -> None:
        """Stop local proxy bridges owned by this service."""
        for bridge in self._proxy_bridges.values():
            bridge.close()
        self._proxy_bridges.clear()
