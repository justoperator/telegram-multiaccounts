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

New installations store application data under
`%LOCALAPPDATA%\Telegram Multiaccounts`, not beside the executable.
`settings.json`, `database.sqlite`, and managed profiles are stored there by
default. Existing installations continue using `%LOCALAPPDATA%\TDataManager` if
that legacy directory exists, preserving settings, database records, and
profiles without moving them.

Imported profiles are copied into managed storage, staged, validated, and
registered without modifying the source. ZIP import rejects traversal paths
and symbolic links. Profile-file operations refuse to run while the app knows
that it launched the profile's Telegram process.

An authorized Telethon session is converted with OpenTele's current-session
conversion and validated before it is marked launchable as a TData profile.
If conversion fails, the app keeps the Telethon session and reports that it
cannot be launched by Telegram Desktop.

Full profile exports contain authorization material. The UI presents a separate
confirmation for them. Metadata-only exports contain account metadata but no
`tdata`. Keep exported archives private and delete them securely when no longer
needed.

Proxy credentials are protected using Windows DPAPI for the current Windows
user. Proxy connection tests check reachability of an HTTP(S) endpoint through
the proxy; they do not prove Telegram Desktop uses that proxy. For TData
profiles with the Telegram Desktop proxy option enabled, the app launches
Telegram Desktop with its supported `tg://socks` handler pointing to a local
bridge, which forwards TCP connections through the selected upstream proxy.
Telegram Desktop asks the user to confirm the proxy.
The bridge is active only while Telegram Multiaccounts remains open. It listens without
local authentication on `127.0.0.1`; other devices on the network cannot
connect, but local applications can use it while it is active.

## Localization

Catalogs live under `locales/<language>/LC_MESSAGES/messages.po`. To add a
language:

1. Copy an existing locale directory and translate its `messages.po` entries.
2. Add the language to `SUPPORTED_LANGUAGES` in
   `src/tdmanager/core/settings.py`.
3. Add the matching `ft.Locale` in `src/tdmanager/ui/shell.py`.
4. Compile catalogs with `uv run pybabel compile -d locales -D messages`.

English message IDs are the fallback when a compiled catalog is missing.

## Limitations

- Authorization status and account count are only as reliable as metadata
  explicitly extracted from the profile; authorization itself is not inferred.
- Merge uses the installed `opentele2` library's account-add operation. The
  library API and Telegram Desktop formats may change; keep backups of source
  profiles before using merge or split.
- The app reports only Telegram processes it started itself as running.
- Telegram Desktop may retain a bridge proxy entry in its profile after
  Telegram Multiaccounts closes; that local endpoint is unavailable until the manager
  launches the profile again.
- No release installer or support guarantee for untested Telegram Desktop
  versions is provided.
