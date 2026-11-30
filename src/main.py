"""Flet entry point for the Telegram Multiaccounts desktop application."""

import flet as ft

from tdmanager.app import create_application


async def main(page: ft.Page) -> None:
    """Create and display the desktop application."""
    await create_application(page)


ft.run(main)
