# API reference

The application's main public components cover settings, database
repositories, account management, profile import and export, and proxy
management. The reference is generated from Python docstrings using the Google
style parser.

## Settings

::: tdmanager.core.settings
    options:
      members:
        - AppSettings
        - SettingsStore
        - SettingsValidationError

## Account management

::: tdmanager.services.account_service
    options:
      members: true
      filters:
        - "!^_"

## Profile import and export

::: tdmanager.services.import_export_service
    options:
      members:
        - ImportExportService

## Proxies

::: tdmanager.services.proxy_service
    options:
      members:
        - ProxyService

## Repositories

::: tdmanager.database.repositories
    options:
      members:
        - ProfileRepository
        - AccountRepository
        - ProxyRepository
        - ProfileProxyAssignmentRepository
