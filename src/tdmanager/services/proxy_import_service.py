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

SUPPORTED_TYPES = {"socks5", "socks4", "http"}
MAX_IMPORT_SIZE = 5 * 1024 * 1024

_TYPE_ALIASES = {
    "socks5": "socks5",
    "socks5h": "socks5",
    "socks4": "socks4",
    "socks4a": "socks4",
    "http": "http",
}
_FIELD_ALIASES = {
    "host": {"host", "ip", "address", "server", "hostname"},
    "port": {"port"},
    "type": {"type", "protocol", "scheme", "proxytype"},
    "username": {"username", "user", "login"},
    "password": {"password", "pass", "pwd"},
    "name": {"name", "title", "label"},
    "url": {"url", "proxy", "proxyurl"},
}


@dataclass(frozen=True)
class ProxyDefinition:
    """A parsed proxy ready to save through ProxyService."""

    name: str
    proxy_type: str
    host: str
    port: int
    username: str | None = None
    password: str | None = None
    rdns: bool = True


class ProxyImportService:
    """Parse proxy definitions from text or local export files."""

    def parse_file(self, file_path: str | Path) -> list[ProxyDefinition]:
        """Parse a supported local proxy export without modifying it."""
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"Proxy import file not found: {path.name}")
        if path.stat().st_size > MAX_IMPORT_SIZE:
            raise ValueError("Proxy import files must be 5 MB or smaller.")
        try:
            contents = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("Proxy import files must use UTF-8 encoding.") from error
        return self.parse_text(contents, path.suffix.lower())

    def parse_text(
        self,
        contents: str,
        file_format: str | None = None,
    ) -> list[ProxyDefinition]:
        """Parse proxy text, optionally selecting a file format by extension."""
        text = contents.strip()
        if not text:
            raise ValueError("The proxy import contains no data.")
        if len(text.encode("utf-8")) > MAX_IMPORT_SIZE:
            raise ValueError("Proxy import files must be 5 MB or smaller.")

        format_name = (file_format or "").lower()
        if format_name == ".xml" or text.startswith("<"):
            return self._parse_xml(text)
        if format_name == ".json" or text[0] in "[{":
            return self._parse_json(text)
        if format_name == ".csv":
            return self._parse_csv(text)
        return self._parse_lines(text)

    def _parse_lines(self, contents: str) -> list[ProxyDefinition]:
        """Parse one proxy URL or cURL command per line."""
        normalized = contents.replace("\\\r\n", " ").replace("\\\n", " ")
        proxies: list[ProxyDefinition] = []
        errors: list[str] = []
        for line_number, raw_line in enumerate(normalized.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                proxies.append(self._parse_curl_or_url(line))
            except ValueError as error:
                errors.append(f"Line {line_number}: {error}")
        return self._require_results(proxies, errors)
