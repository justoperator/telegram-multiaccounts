"""Settings page with appearance, language, executable, and storage path."""

from collections.abc import Awaitable, Callable, Sequence

import flet as ft

from tdmanager.core.timezone import (
    SYSTEM_TIMEZONE,
    get_available_timezones,
)
from tdmanager.database.models import ProxyRecord
from tdmanager.i18n.translator import Translator
# WIP: initial draft implementation
