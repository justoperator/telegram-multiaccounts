# User guide

## Screenshots and demo

| Sessions | Accounts |
| --- | --- |
| ![Sessions page](https://raw.githubusercontent.com/justoperator/telegram-multiaccounts/main/example/sessions.png) | ![Accounts page](https://raw.githubusercontent.com/justoperator/telegram-multiaccounts/main/example/accounts.png) |
| **Proxies**<br>![Proxies page](https://raw.githubusercontent.com/justoperator/telegram-multiaccounts/main/example/proxies.png) | **Settings**<br>![Settings page](https://raw.githubusercontent.com/justoperator/telegram-multiaccounts/main/example/sesttings.png) |
| **Navigation**<br>![Navigation menu](https://raw.githubusercontent.com/justoperator/telegram-multiaccounts/main/example/navigate_menu.png) | |

[Watch the demo video](https://github.com/justoperator/telegram-multiaccounts/blob/main/example/usage_video.mp4).

## Add a Telegram Desktop profile

On the **Sessions** tab, you can:

- Register an existing profile directory containing `tdata`. The application
  references that directory without copying it.
- Select **Import** to choose a ZIP archive. The archive contents are validated
  and copied into the application's managed profile directory; the source
  archive is not modified.
- Give the profile a custom name and change it later in the profile row.

In **Settings**, select the Telegram Desktop executable. The launch button opens
the registered TData profile in the genuine Telegram Desktop application.

## Import a Telethon session or sign in by phone

**Import .session** adds selected Telethon session files. The application then
checks authorization and attempts to convert eligible sessions to TData.
**Phone login** starts an explicit sign-in flow using your phone number, the
Telegram code, and—if enabled—your two-step verification password. You can
choose a proxy for these network requests.

If conversion fails, the session remains Telethon-only and cannot be launched
in Telegram Desktop. The presence of a session file or a running process does
not by itself confirm that an account is authorized.

## The three profile actions

- **Export** lets you choose between account metadata and a full archive
  containing TData. A full archive contains authorization data; keep it private.
- **Extract accounts** reads account IDs from TData and updates the application's
  account metadata. This does not check authorization.
- **Unlink profile** removes the profile from the application and deletes its
  associated account metadata and proxy assignment. The profile files remain on
  disk. Close Telegram Desktop first if the application launched that profile.

## Accounts

The **Accounts** tab shows accounts from all imported profiles. Use the global
search field to find accounts by name, phone number, Telegram ID, or username.
Refreshing account details explicitly connects to Telegram and may download
profile information and an avatar. Individual displayed fields can be copied.

An account's status remains unknown until an explicit network check is made.
The presence of `tdata` or a running Telegram Desktop process does not confirm
authorization.

## Merge and split profiles

**Merge** creates a new profile from selected TData profiles. **Split** creates
a separate profile for each account in the selected profile. Both operations
require the source profiles to be stopped. Back up the source profiles first:
compatibility depends on the Telegram Desktop data format and the version of
the TData processing library.

## Proxies

1. On the **Proxies** page, add a SOCKS5, SOCKS4, or HTTP proxy. A username and
   password are optional.
2. Run a test to check whether an HTTP(S) endpoint is reachable through the
   proxy. A successful test does not prove that Telegram Desktop is using it.
3. Assign the proxy to a profile or choose a default proxy in **Settings**.
4. To route Telegram Desktop launches through a proxy, enable **Use proxy with
   Telegram Desktop** in **Settings**. This applies to new TData profile
   launches; a profile-specific proxy takes precedence over the default.
5. Confirm the proxy in Telegram Desktop and keep Telegram Multiaccounts open
   while the profile is running. The application uses a local SOCKS5 bridge to
   connect Telegram Desktop to the selected proxy.

The default proxy is also used for the application's Telegram API requests.
Telethon-only profiles cannot be launched in Telegram Desktop.

## Settings

On the **Settings** page, you can choose the theme, language, time zone, Telegram
Desktop executable, managed profile directory, default proxy, and Telegram
Desktop proxy option. Changing the profile directory affects future imports
and generated profiles; existing files are not moved automatically.
