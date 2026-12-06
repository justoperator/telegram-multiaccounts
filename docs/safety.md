# Security and limitations

## Sensitive files

`tdata` directories, Telethon `.session` files, and full ZIP exports may contain
material that can provide access to an account. Do not share them or store them
in shared or unsecured directories. A **Metadata only** export does not include
`tdata`; a full export requires a separate confirmation in the interface.

New installations store application data in
`%LOCALAPPDATA%\Telegram Multiaccounts`. If the legacy
`%LOCALAPPDATA%\TDataManager` directory exists, the application continues using
it to preserve existing settings and profiles. On Windows, proxy passwords are
protected with DPAPI for the current Windows user.

## Telegram Desktop proxy

When launching a TData profile, the application can give Telegram Desktop the
address of a local SOCKS5 bridge that forwards connections through the selected
upstream proxy. The bridge listens only on `127.0.0.1`, but other applications
on the same computer can connect to it while it is running. Keep the manager
open while Telegram Desktop is using the bridge. Telegram Desktop may retain the
proxy entry after the manager closes; disable the unavailable local entry in
Telegram Desktop's network settings if needed.

A proxy test checks an HTTP(S) connection through the proxy. It does not confirm
Telegram Desktop routing or Telegram API availability.

## Verification limits

- Authorization remains unknown until it is explicitly checked through a
  network operation.
- The application detects only Telegram processes that it started itself.
- Merge and split depend on the Telegram Desktop data format and the
  `opentele2` API; keep backups of the original profiles.
- No installer or compatibility guarantee for untested Telegram Desktop
  versions is provided.
