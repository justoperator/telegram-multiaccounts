"""Tests for profile registration and Telegram Desktop process launching."""

from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import pytest
import socks

from tdmanager.core.telegram_paths import detect_telegram_executable
from tdmanager.database.engine import Database
from tdmanager.database.repositories import ProfileRepository
from tdmanager.services import telegram_desktop
from tdmanager.services.telegram_desktop import TelegramDesktopService


def create_service(
    tmp_path: Path, executable: Path | None = None
) -> TelegramDesktopService:
    """Create an isolated profile service backed by a temporary database."""
    database = Database(tmp_path / "database.sqlite")
    return TelegramDesktopService(
        ProfileRepository(database),
        str(executable) if executable is not None else None,
    )


def test_registering_profile_stores_its_parent_without_copying_files(
    tmp_path: Path,
) -> None:
    """Register a synthetic tdata directory as a path reference only."""
    work_directory = tmp_path / "telegram-profile"
    tdata_directory = work_directory / "tdata"
    tdata_directory.mkdir(parents=True)
    (tdata_directory / "key_data").write_bytes(b"synthetic test marker")
    service = create_service(tmp_path)

    profile = service.register_profile(str(tdata_directory), "Personal")

    assert profile.display_name == "Personal"
    assert profile.storage_path == str(work_directory.resolve())
    assert (tdata_directory / "key_data").read_bytes() == b"synthetic test marker"
    assert len(service.list_profiles()) == 1


def test_registration_rejects_directories_without_tdata(tmp_path: Path) -> None:
    """Do not register an arbitrary folder as a Telegram profile."""
    selected = tmp_path / "not-a-profile"
    selected.mkdir()
    service = create_service(tmp_path)

    with pytest.raises(ValueError, match="not a Telegram profile"):
        service.register_profile(str(selected))


def test_launch_uses_a_separate_workdir_without_a_shell(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Pass the selected profile path as an argument to the genuine executable."""
    executable = tmp_path / "Telegram.exe"
    executable.touch()
    work_directory = tmp_path / "profile"
    tdata_directory = work_directory / "tdata"
    tdata_directory.mkdir(parents=True)
    (tdata_directory / "key_datas").touch()
    service = create_service(tmp_path, executable)
    profile = service.register_profile(str(work_directory))
    process = SimpleNamespace(pid=4321, poll=lambda: None)
    captured: dict[str, object] = {}

    def fake_popen(args: list[str], **kwargs: object) -> SimpleNamespace:
        captured["args"] = args
        captured.update(kwargs)
        return process

    monkeypatch.setattr(telegram_desktop.subprocess, "Popen", fake_popen)

    assert service.launch(profile) == 4321
    assert captured["args"] == [
        str(executable.resolve()),
        "-workdir",
        str(work_directory.resolve()),
    ]
    assert captured["shell"] is False
    assert captured["cwd"] == str(tmp_path.resolve())
    assert service.is_running(profile.id)


def test_launch_passes_loopback_proxy_link(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Forward an assigned proxy to Telegram Desktop through a SOCKS deep link."""
    executable = tmp_path / "Telegram.exe"
    executable.touch()
    work_directory = tmp_path / "profile"
    tdata_directory = work_directory / "tdata"
    tdata_directory.mkdir(parents=True)
    (tdata_directory / "key_data").touch()
    service = create_service(tmp_path, executable)
    profile = service.register_profile(str(work_directory))
    process = SimpleNamespace(pid=4321, poll=lambda: None)
    captured: dict[str, object] = {}

    def fake_popen(args: list[str], **kwargs: object) -> SimpleNamespace:
        captured["args"] = args
        captured.update(kwargs)
        return process

    monkeypatch.setattr(telegram_desktop.subprocess, "Popen", fake_popen)

    try:
        assert (
            service.launch(
                profile,
                (socks.SOCKS5, "proxy.example", 1080, True, "user", "password"),
            )
            == 4321
        )

        arguments = captured["args"]
        assert isinstance(arguments, list)
        assert arguments[-2] == "--"
        link = urlsplit(arguments[-1])
        assert link.scheme == "tg"
        assert link.netloc == "socks"
        query = parse_qs(link.query)
        assert query["server"] == ["127.0.0.1"]
        assert 20000 <= int(query["port"][0]) < 60000
        assert set(query) == {"server", "port"}
        assert captured["shell"] is False
    finally:
        service.close()


def test_removing_profile_keeps_its_directory(tmp_path: Path) -> None:
    """Unlink profile metadata without deleting the user's files."""
    work_directory = tmp_path / "profile"
    tdata_directory = work_directory / "tdata"
    tdata_directory.mkdir(parents=True)
    (tdata_directory / "key_data").touch()
    service = create_service(tmp_path)
    profile = service.register_profile(str(work_directory))

    service.remove_profile(profile.id)

    assert service.list_profiles() == []
    assert tdata_directory.is_dir()


def test_executable_detection_finds_common_user_install_location(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Discover Telegram Desktop under the standard per-user install folder."""
    local_app_data = tmp_path / "local"
    executable = local_app_data / "Programs" / "Telegram Desktop" / "Telegram.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.delenv("ProgramFiles", raising=False)
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)

    assert detect_telegram_executable() == executable.resolve()
