# Telegram Multiaccounts

Telegram Multiaccounts is a Windows desktop application for managing Telegram
Desktop profiles. It launches the genuine Telegram Desktop application rather
than replacing it with its own client.

## Features

- Register, import, rename, launch, and unlink TData profiles.
- Import Telethon `.session` files and sign in by phone number. Authorized
  sessions that are successfully converted to TData can be launched in Telegram
  Desktop; other sessions remain available to Telethon only.
- Extract account metadata from TData, search across profiles, and explicitly
  refresh account details through the Telegram API.
- Merge and split TData profiles, and export metadata or a full archive.
- Manage proxies with separate settings for Telethon network requests and
  Telegram Desktop launches.
- Use the interface in English or Ukrainian, choose a theme, and configure
  application paths.

## Get started

See [installation](installation.md) to run the application from source, or the
[user guide](user-guide.md) for instructions on importing profiles, managing
accounts, and configuring proxies.

Profile files, Telethon sessions, and full archives contain sensitive
authorization data. Review [security and limitations](safety.md) before using
the application.
