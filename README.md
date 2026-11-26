# Telegram Multiaccounts

Telegram Multiaccounts is a Windows desktop application for organizing Telegram Desktop
profiles. It launches the genuine Telegram Desktop executable and does not
replace it with a Telegram client.

Documentation: [user guide and API reference](https://justoperator.github.io/telegram-multiaccounts/).

## Features

- Home views for sessions and accounts, with global account search and
  individually copyable account fields.
- Profile registration, rename, launch, unlink, import, export, merge, and split.
- Account metadata extraction from `tdata`; optional refresh through Telegram's
  network API is an explicit operation.
- Import Telethon `.session` files or sign in by phone; authorized sessions are
  converted to managed `tdata` so they can be launched in Telegram Desktop.
  Sessions that cannot be authorized or converted remain Telethon-only.
- Proxy definition management, connection testing, and saved profile
  assignments. A selected default proxy is used for Telethon requests and for
  TData profile launches when the Telegram Desktop proxy option is enabled,
  unless a profile proxy is assigned. Telegram Desktop receives the proxy
  through a loopback-only SOCKS5 bridge;
  confirm the proxy in Telegram Desktop and keep Telegram Multiaccounts open while that
  profile is running. Telethon-only profiles continue to use the proxy for
  Telethon operations only.
- English and Ukrainian UI, light/dark/system themes, and configurable
  executable and managed-profile paths.
- Local SQLite metadata and Windows DPAPI protection for saved proxy
  credentials.

Account authorization is shown as unknown until explicitly checked. A running
Telegram process or the presence of a `tdata` folder does not prove that an
account is authorized. Account detail refresh connects to Telegram and may
download the account's avatar when requested.

## Run from source

From the project directory in PowerShell:

```powershell
uv sync --group dev
uv run pybabel compile -d locales -D messages
uv run flet run
```

Run checks with:

```powershell
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Preview the documentation locally with `uv sync --group docs` followed by
`uv run mkdocs serve`. Build the deployable site with `uv run mkdocs build --strict`.

## Profile and credential safety
