"""Profile import, export, merge, and split service."""

import logging
import os
import re
import shutil
import tempfile
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path

from opentele2.api import API
from opentele2.td import TDesktop

from tdmanager.database.models import (
    PROFILE_SOURCE_TDATA,
    AccountRecord,
    ProfileRecord,
)
from tdmanager.database.repositories import AccountRepository, ProfileRepository
