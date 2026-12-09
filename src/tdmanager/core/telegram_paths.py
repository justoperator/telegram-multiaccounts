"""Telegram Desktop executable discovery."""

import os
from pathlib import Path


def detect_telegram_executable() -> Path | None:
    """Return the first existing Telegram Desktop executable in common locations."""
    candidates = [
        Path(os.environ.get("APPDATA", "")) / "Telegram Desktop" / "Telegram.exe",
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Programs"
        / "Telegram Desktop"
        / "Telegram.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Telegram Desktop" / "Telegram.exe",
    ]
    for variable in ("ProgramFiles", "ProgramFiles(x86)"):
        root = os.environ.get(variable)
        if root:
            candidates.append(Path(root) / "Telegram Desktop" / "Telegram.exe")
    return next(
        (candidate.resolve() for candidate in candidates if candidate.is_file()), None
    )
