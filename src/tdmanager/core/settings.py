"""Validated, versioned application settings persistence."""

import json
import logging
import os
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tdmanager.core.timezone import SYSTEM_TIMEZONE, is_valid_timezone
