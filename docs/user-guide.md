# User guide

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
