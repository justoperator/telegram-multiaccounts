# Telegram Multiaccounts

[![License: Apache 2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE.txt)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Windows](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)](https://www.microsoft.com/windows)
[![Documentation](https://img.shields.io/badge/docs-online-brightgreen)](https://justoperator.github.io/telegram-multiaccounts/)
[![GitHub stars](https://img.shields.io/github/stars/justoperator/telegram-multiaccounts)](https://github.com/justoperator/telegram-multiaccounts)

A Windows desktop app for managing multiple Telegram accounts and profiles in
one place. It launches the genuine Telegram Desktop application; it is not a
replacement Telegram client.

## What you can do

- Organize Telegram Desktop profiles, give them names, and open their account
  lists.
- Launch TData profiles in separate Telegram Desktop working directories.
  Running several instances at once depends on the Telegram Desktop build.
- Import TData profiles from a directory or ZIP, and import Telethon `.session`
  files or sign in by phone. Eligible authorized Telethon sessions can be
  converted to TData for Telegram Desktop.
- Find accounts across profiles, review their metadata, and copy individual
  fields.
- Add SOCKS5, SOCKS4, or HTTP proxies, test connectivity, and assign a proxy
  to a profile or set a default.
- Merge or split TData profiles and export account metadata or a full profile
  archive.

## Screenshots and demo

| Sessions | Accounts |
| --- | --- |
| ![Sessions](example/sessions.png) | ![Accounts](example/accounts.png) |
| **Proxies**<br>![Proxies](example/proxies.png) | **Settings**<br>![Settings](example/sesttings.png) |
| **Navigation**<br>![Navigation menu](example/navigate_menu.png) | **Demo video**<br>![Video](https://github.com/user-attachments/assets/e98adb93-d673-4962-aadd-be62c0bf2c91) |

## Proxies

The app can use proxies for its Telegram API requests and, for TData profiles,
route Telegram Desktop through a local SOCKS5 bridge. Select a proxy, enable
**Use proxy with Telegram Desktop** in Settings, confirm the proxy in Telegram
Desktop, and keep this app open while the profile is running. A connection test
checks access to an HTTP(S) endpoint; it does not verify Telegram Desktop
routing. Telethon-only sessions use proxies for Telethon requests, not for
Telegram Desktop.

## Run from source

Requires Windows, Python 3.10 or later, and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync --group dev
uv run pybabel compile -d locales -D messages
uv run flet run
```

Run checks:

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

## Data and safety

Application data is stored under `%LOCALAPPDATA%\Telegram Multiaccounts`.
Existing installations continue using `%LOCALAPPDATA%\TDataManager` when that
directory exists. Proxy passwords are protected with Windows DPAPI.

TData directories, Telethon session files, and full profile exports contain
sensitive authorization data. Keep them private. Authorization is not inferred
from a running process or the presence of a profile folder. Back up profiles
before merge or split operations.

## Documentation

- [Installation and launch](docs/installation.md)
- [User guide](docs/user-guide.md)
- [Security and limitations](docs/safety.md)
- [Online documentation](https://justoperator.github.io/telegram-multiaccounts/)

The project currently runs from source; a ready-to-use installer is not
provided.
