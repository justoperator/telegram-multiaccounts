"""Persistence operations for profiles, accounts, proxies, and assignments."""

from collections.abc import Sequence
from datetime import datetime, timezone

from sqlalchemy import delete, func, select

from tdmanager.database.engine import Database
from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    PROFILE_SOURCE_TELETHON,
    AccountRecord,
    ProfileProxyAssignment,
    ProfileRecord,
    ProxyRecord,
)
