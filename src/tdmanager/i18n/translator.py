"""gettext-backed application translations."""

import gettext
from pathlib import Path

from tdmanager.core.settings import SUPPORTED_LANGUAGES


class Translator:
    """Translate application messages using compiled gettext catalogs."""

    def __init__(self, language: str, localedir: Path | None = None) -> None:
        """Load a language catalog, falling back to English message IDs."""
        if language not in SUPPORTED_LANGUAGES:
            language = "en"
        if localedir is None:
            localedir = Path(__file__).resolve().parents[3] / "locales"
        self.language = language
        self._catalog = gettext.translation(
            "messages",
            localedir=str(localedir),
            languages=[language, "en"],
            fallback=True,
        )

    def translate(self, message: str) -> str:
        """Return the translated message or its English source text."""
        return self._catalog.gettext(message)
