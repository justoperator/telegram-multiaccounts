"""Globally searchable account metadata view."""

from collections.abc import Awaitable, Callable, Sequence

import flet as ft

from tdmanager.core.timezone import SYSTEM_TIMEZONE, format_datetime
from tdmanager.database.models import AccountRecord
from tdmanager.i18n.translator import Translator
