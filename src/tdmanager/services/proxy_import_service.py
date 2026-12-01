"""Parse common proxy URL, cURL, XML, CSV, and JSON exports."""

import csv
import io
import json
import re
import shlex
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit
