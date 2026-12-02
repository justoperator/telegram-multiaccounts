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

    def _parse_curl_or_url(self, value: str) -> ProxyDefinition:
        """Parse a proxy URL, address tuple, or curl proxy option."""
        tokens = shlex.split(value, posix=True)
        proxy_value: str | None = None
        credentials: str | None = None
        index = 0
        while index < len(tokens):
            token = tokens[index]
            if token in {"-x", "--proxy"} and index + 1 < len(tokens):
                index += 1
                proxy_value = tokens[index]
            elif token.startswith("--proxy="):
                proxy_value = token.partition("=")[2]
            elif token in {"-U", "--proxy-user"} and index + 1 < len(tokens):
                index += 1
                credentials = tokens[index]
            elif token.startswith("--proxy-user="):
                credentials = token.partition("=")[2]
            index += 1

        if proxy_value is not None:
            proxy = self._parse_url(proxy_value, default_type="http")
            if credentials is not None:
                proxy = self._with_credentials(proxy, credentials)
            return proxy

        if value.lstrip().lower().startswith("curl "):
            raise ValueError("The cURL command must include -x or --proxy.")
        return self._parse_url(value)

    def _parse_url(
        self,
        value: str,
        *,
        default_type: str = "socks5",
        name: str | None = None,
    ) -> ProxyDefinition:
        """Parse a URL or host:port[:username:password] proxy value."""
        value = value.strip().strip("\"'")
        if not value:
            raise ValueError("Proxy address is empty.")
        if "://" not in value:
            parts = value.split(":")
            if len(parts) == 4 and parts[1].isdigit():
                host, port, username, password = parts
                return self._definition(
                    host,
                    port,
                    default_type,
                    username=username,
                    password=password,
                    name=name,
                )
            value = f"{default_type}://{value}"

        try:
            parsed = urlsplit(value)
            host = parsed.hostname
            port = parsed.port
        except ValueError as error:
            raise ValueError("Proxy URL has an invalid host or port.") from error
        if not host or port is None:
            raise ValueError("Proxy URL must include a host and port.")

        proxy_type = _TYPE_ALIASES.get(parsed.scheme.lower())
        if proxy_type is None:
            raise ValueError(f"Unsupported proxy type: {parsed.scheme}.")
        username = unquote(parsed.username) if parsed.username else None
        password = unquote(parsed.password) if parsed.password else None
        return self._definition(
            host,
            str(port),
            proxy_type,
            username=username,
            password=password,
            name=name,
            rdns=parsed.scheme.lower() in {"socks5", "socks5h", "socks4", "socks4a"},
        )

    def _parse_csv(self, contents: str) -> list[ProxyDefinition]:
        """Parse CSV with headers or host,port,user,password rows."""
        sample = contents[:2048]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        rows = list(csv.reader(io.StringIO(contents), dialect))
        rows = [row for row in rows if any(cell.strip() for cell in row)]
        if not rows:
            raise ValueError("The CSV file contains no proxy rows.")

        first_keys = {self._normalize_key(cell) for cell in rows[0]}
        has_header = any(
            first_keys.intersection(aliases) for aliases in _FIELD_ALIASES.values()
        )
        if has_header:
            headers = [self._normalize_key(cell) for cell in rows.pop(0)]
            proxies = []
            errors = []
            for row_number, row in enumerate(rows, start=2):
                fields = dict(zip(headers, row, strict=False))
                try:
                    proxies.append(self._from_fields(fields))
                except ValueError as error:
                    errors.append(f"Row {row_number}: {error}")
            return self._require_results(proxies, errors)

        proxies = []
        errors = []
        for row_number, row in enumerate(rows, start=1):
            try:
                values = [cell.strip() for cell in row]
                if values and values[0].lower() in _TYPE_ALIASES:
                    values = values + [""] * (5 - len(values))
                    proxy_type, host, port, username, password = values[:5]
                else:
                    values = values + [""] * (5 - len(values))
                    host, port, username, password, proxy_type = values[:5]
                proxies.append(
                    self._definition(
                        host,
                        port,
                        proxy_type or "socks5",
                        username=username or None,
                        password=password or None,
                    )
                )
            except ValueError as error:
                errors.append(f"Row {row_number}: {error}")
        return self._require_results(proxies, errors)

    def _parse_json(self, contents: str) -> list[ProxyDefinition]:
        """Parse JSON arrays/objects and simple lists of proxy strings."""
        try:
            data = json.loads(contents)
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid JSON at line {error.lineno}.") from error

        proxies: list[ProxyDefinition] = []
        errors: list[str] = []

        def visit(value: object, name: str | None = None) -> None:
            if isinstance(value, str):
                try:
                    proxies.append(self._parse_url(value, name=name))
                except ValueError as error:
                    errors.append(str(error))
                return
            if isinstance(value, list):
                for item in value:
                    visit(item)
                return
            if not isinstance(value, dict):
                return

            fields = {
                self._normalize_key(str(key)): item for key, item in value.items()
            }
            if self._has_host_and_port(fields):
                try:
                    proxies.append(self._from_fields(fields, name=name))
                except ValueError as error:
                    errors.append(str(error))
                return

            for key, item in value.items():
                key_text = str(key)
                if key_text.lower() in {"proxies", "proxy", "servers", "items", "data"}:
                    visit(item)
                elif isinstance(item, (dict, list, str)):
                    visit(item, key_text)

        visit(data)
        return self._require_results(proxies, errors)

    def _parse_xml(self, contents: str) -> list[ProxyDefinition]:
        """Parse XML records with common host/port field names."""
        if re.search(r"<!DOCTYPE|<!ENTITY", contents, re.IGNORECASE):
            raise ValueError("XML DTD and entity declarations are not allowed.")
        try:
            root = ET.fromstring(contents)
        except ET.ParseError as error:
            raise ValueError(f"Invalid XML: {error}.") from error

        proxies: list[ProxyDefinition] = []
        errors: list[str] = []
        for element in root.iter():
            fields = {
                self._normalize_key(key): value for key, value in element.attrib.items()
            }
            for child in list(element):
                if child.text:
                    fields[self._normalize_key(child.tag)] = child.text.strip()
            if self._has_host_and_port(fields):
                try:
                    proxies.append(self._from_fields(fields))
                except ValueError as error:
                    errors.append(str(error))
            elif not list(element) and element.text and element.text.strip():
                try:
                    proxies.append(self._parse_url(element.text.strip()))
                except ValueError:
                    continue
        return self._require_results(proxies, errors)

    def _from_fields(
        self,
        fields: dict[str, object],
        *,
        name: str | None = None,
    ) -> ProxyDefinition:
        """Normalize a record with common proxy field aliases."""
        normalized = {
            self._normalize_key(key): str(value).strip()
            for key, value in fields.items()
            if value is not None
        }
        url = self._field(normalized, "url")
        if url:
            return self._parse_url(url, name=name or self._field(normalized, "name"))
        host = self._field(normalized, "host")
        port = self._field(normalized, "port")
        proxy_type = self._field(normalized, "type") or "socks5"
        return self._definition(
            host,
            port,
            proxy_type,
            username=self._field(normalized, "username") or None,
            password=self._field(normalized, "password") or None,
            name=name or self._field(normalized, "name"),
        )

    def _definition(
        self,
        host: str,
        port: str,
        proxy_type: str,
        *,
        username: str | None = None,
        password: str | None = None,
        name: str | None = None,
        rdns: bool = True,
    ) -> ProxyDefinition:
        """Validate normalized values before they reach persistence."""
        host = host.strip()
        proxy_type = _TYPE_ALIASES.get(proxy_type.strip().lower(), "")
        try:
            port_number = int(port)
        except (TypeError, ValueError) as error:
            raise ValueError("Proxy port must be an integer.") from error
        if not host:
            raise ValueError("Proxy host is required.")
        if not proxy_type:
            raise ValueError("Unsupported proxy type.")
        if not 1 <= port_number <= 65535:
            raise ValueError("Proxy port must be between 1 and 65535.")
        return ProxyDefinition(
            name=(name or f"{host}:{port_number}").strip(),
            proxy_type=proxy_type,
            host=host,
            port=port_number,
            username=username,
            password=password,
            rdns=rdns,
        )

    @staticmethod
    def _with_credentials(
        proxy: ProxyDefinition,
        credentials: str,
    ) -> ProxyDefinition:
        """Override URL credentials with cURL's explicit proxy-user value."""
        username, separator, password = credentials.partition(":")
        if not separator:
            password = ""
        return ProxyDefinition(
            name=proxy.name,
            proxy_type=proxy.proxy_type,
            host=proxy.host,
            port=proxy.port,
            username=unquote(username) or None,
            password=unquote(password) or None,
            rdns=proxy.rdns,
        )

    @staticmethod
    def _normalize_key(value: str) -> str:
        """Normalize field names across XML, CSV, and JSON variants."""
        return re.sub(r"[^a-z0-9]", "", value.lower().split("}")[-1])

    @classmethod
    def _field(cls, fields: dict[str, str], field: str) -> str:
        """Return the first recognized alias for a normalized field."""
        for alias in _FIELD_ALIASES[field]:
            value = fields.get(alias)
            if value:
                return value
        return ""

    @classmethod
    def _has_host_and_port(cls, fields: dict[str, object]) -> bool:
        """Check whether a normalized record provides host and port."""
        keys = set(fields)
        return bool(
            keys.intersection(_FIELD_ALIASES["host"])
            and keys.intersection(_FIELD_ALIASES["port"])
        )

    @staticmethod
    def _require_results(
        proxies: list[ProxyDefinition],
        errors: list[str],
    ) -> list[ProxyDefinition]:
        """Return valid records or report why no records could be imported."""
        if proxies:
            return proxies
        detail = errors[0] if errors else "No supported proxy records were found."
        raise ValueError(detail)
