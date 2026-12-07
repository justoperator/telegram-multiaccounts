"""Tests for proxy assignment controls."""

from datetime import datetime, timezone
from unittest.mock import Mock

import flet as ft
import pytest

from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    ProfileProxyAssignment,
    ProfileRecord,
    ProxyRecord,
)
from tdmanager.i18n.translator import Translator
from tdmanager.ui.pages.proxies import (
    _build_assignment_row,
    _build_proxy_row,
    _proxy_status_color,
    _ProxyForm,
)
