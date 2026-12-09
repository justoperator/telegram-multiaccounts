"""Tests for gettext lookup and English fallback."""

from pathlib import Path

from babel.messages.mofile import write_mo
from babel.messages.pofile import read_po

from tdmanager.i18n.translator import Translator


def test_ukrainian_catalog_lookup(tmp_path: Path) -> None:
    """Load a compiled Ukrainian catalog from the checked-in source catalog."""
    source = (
        Path(__file__).parents[1] / "locales" / "uk" / "LC_MESSAGES" / "messages.po"
    )
    catalog_directory = tmp_path / "uk" / "LC_MESSAGES"
    catalog_directory.mkdir(parents=True)
    with source.open(encoding="utf-8") as source_file:
        catalog = read_po(source_file, locale="uk")
    with (catalog_directory / "messages.mo").open("wb") as compiled_file:
        write_mo(compiled_file, catalog)

    translator = Translator("uk", tmp_path)

    assert translator.translate("Home") == "Головна"


def test_missing_catalog_falls_back_to_english(tmp_path: Path) -> None:
    """Use English message IDs when no compiled catalog is available."""
    translator = Translator("uk", tmp_path / "missing")

    assert translator.translate("Home") == "Home"
