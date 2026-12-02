"""Safe registration and process launching for Telegram Desktop profiles."""

import subprocess
from pathlib import Path
from subprocess import Popen

from tdmanager.database.models import PROFILE_SOURCE_TDATA, ProfileRecord
from tdmanager.database.repositories import ProfileRepository
from tdmanager.services.telegram_proxy_bridge import (
    ProxyConfig,
    TelegramDesktopProxyBridge,
)
