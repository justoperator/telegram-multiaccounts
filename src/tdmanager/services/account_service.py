"""Account metadata extraction and management service."""

import logging
from collections.abc import Sequence
from pathlib import Path

from opentele2 import td
from opentele2.api import API, UseCurrentSession
from opentele2.td import TDesktop
from opentele2.tl import TelegramClient

from tdmanager.database.models import AccountRecord
from tdmanager.database.repositories import AccountRepository, ProfileRepository
