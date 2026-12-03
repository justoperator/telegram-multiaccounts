"""Proxy management service with secure storage and testing."""

import asyncio
import logging
import socket
import ssl
from collections.abc import Sequence
from urllib.parse import urlparse

import socks

from tdmanager.core.credentials import protect_secret, reveal_secret
from tdmanager.database.models import ProfileProxyAssignment, ProxyRecord
from tdmanager.database.repositories import (
    ProfileProxyAssignmentRepository,
    ProxyRepository,
)

logger = logging.getLogger(__name__)

PROXY_TYPES = {"socks5", "socks4", "http"}


class ProxyService:
    """Manage encrypted proxy definitions, connectivity tests, and assignments.

    Stored credentials are protected using the application's credential helper.
    Listing proxies omits credentials; they are revealed only when an explicit
    operation needs them.
    """

    def __init__(
        self,
        proxy_repo: ProxyRepository,
        assignment_repo: ProfileProxyAssignmentRepository,
    ) -> None:
        """Create a proxy service with repositories."""
        self._proxy_repo = proxy_repo
        self._assignment_repo = assignment_repo

    def list_proxies(self, active_only: bool = False) -> Sequence[ProxyRecord]:
        """List proxy definitions while redacting usernames and passwords.

        Args:
            active_only: If true, include only enabled proxy definitions.

        Returns:
            Proxy records with credential fields cleared.
        """
        proxies = self._proxy_repo.list_proxies(active_only)
        for proxy in proxies:
            proxy.username = None
            proxy.password = None
        return proxies

    def get_proxy(self, proxy_id: int) -> ProxyRecord | None:
        """Retrieve a proxy and reveal credentials for an explicit operation.

        Legacy plaintext credentials are protected before being returned.

        Args:
            proxy_id: Database ID of the proxy.

        Returns:
            The proxy with available credentials revealed, or ``None`` if it
            does not exist.
        """
        proxy = self._proxy_repo.get_proxy(proxy_id)
        if proxy is None:
            return None

        updates: dict[str, str] = {}
        for field in ("username", "password"):
            value = getattr(proxy, field)
            if value and not value.startswith("dpapi:v1:"):
                updates[field] = protect_secret(value)
        if updates:
            self._proxy_repo.update_proxy(proxy_id, **updates)
        if proxy.username:
            proxy.username = reveal_secret(proxy.username)
        if proxy.password:
            proxy.password = reveal_secret(proxy.password)
        return proxy

    def add_proxy(
        self,
        name: str,
        proxy_type: str,
        host: str,
        port: int,
        username: str | None = None,
        password: str | None = None,
        rdns: bool = True,
    ) -> ProxyRecord:
        """Validate and store a proxy definition with protected credentials.

        Args:
            name: User-facing name for the proxy.
            proxy_type: Supported type: ``socks5``, ``socks4``, or ``http``.
            host: Proxy server host name or IP address.
            port: Proxy server port from 1 through 65535.
            username: Optional authentication username.
            password: Optional authentication password.
            rdns: Whether SOCKS proxy DNS resolution is remote.

        Returns:
            The newly stored proxy record.

        Raises:
            ValueError: If the proxy type, host, or port is invalid.
        """
        proxy_type = proxy_type.lower()
        if proxy_type not in PROXY_TYPES:
            raise ValueError(
                f"Unsupported proxy type: {proxy_type}. Supported: {PROXY_TYPES}"
            )

        if not host or not host.strip():
            raise ValueError("Host is required")

        if not isinstance(port, int) or port <= 0 or port > 65535:
            raise ValueError("Port must be between 1 and 65535")

        return self._proxy_repo.add_proxy(
            name=name.strip(),
            proxy_type=proxy_type,
            host=host.strip(),
            port=port,
            username=protect_secret(username.strip()) if username else None,
            password=protect_secret(password.strip()) if password else None,
            rdns=rdns,
        )

    def update_proxy(
        self,
        proxy_id: int,
        name: str | None = None,
        proxy_type: str | None = None,
        host: str | None = None,
        port: int | None = None,
        username: str | None = None,
        password: str | None = None,
        rdns: bool | None = None,
        is_active: bool | None = None,
    ) -> ProxyRecord | None:
        """Update supplied fields on an existing proxy definition.

        Args:
            proxy_id: Database ID of the proxy to update.
            name: Optional replacement display name.
            proxy_type: Optional replacement supported proxy type.
            host: Optional replacement host.
            port: Optional replacement port.
            username: Optional replacement username.
            password: Optional replacement password.
            rdns: Optional remote-DNS setting for SOCKS proxies.
            is_active: Optional enabled state.

        Returns:
            The updated record, or ``None`` if the proxy does not exist.

        Raises:
            ValueError: If the provided type or port is invalid.
        """
        if proxy_type is not None:
            proxy_type = proxy_type.lower()
            if proxy_type not in PROXY_TYPES:
                raise ValueError(f"Unsupported proxy type: {proxy_type}")

        if port is not None and (port <= 0 or port > 65535):
            raise ValueError("Port must be between 1 and 65535")

        return self._proxy_repo.update_proxy(
            proxy_id=proxy_id,
            name=name.strip() if name else None,
            proxy_type=proxy_type,
            host=host.strip() if host else None,
            port=port,
            username=protect_secret(username.strip()) if username else None,
            password=protect_secret(password.strip()) if password else None,
            rdns=rdns,
            is_active=is_active,
        )

    def delete_proxy(self, proxy_id: int) -> bool:
        """Delete a proxy and any profile assignments that reference it.

        Args:
            proxy_id: Database ID of the proxy to delete.

        Returns:
            ``True`` if a record was deleted; otherwise, ``False``.
        """
        return self._proxy_repo.delete_proxy(proxy_id)

    def assign_proxy_to_profile(self, profile_id: int, proxy_id: int) -> bool:
        """Save a proxy assignment for a registered profile.

        The assignment is used by Telethon operations and, when enabled in
        Settings, by Telegram Desktop launches through the local proxy bridge.

        Args:
            profile_id: Database ID of the profile.
            proxy_id: Database ID of the proxy to assign.

        Returns:
            ``True`` after the assignment is saved.

        Raises:
            LookupError: If the proxy does not exist.
        """
        proxy = self._proxy_repo.get_proxy(proxy_id)
        if not proxy:
            raise LookupError("Proxy not found")

        self._assignment_repo.assign_proxy(profile_id, proxy_id)
        return True

    def remove_proxy_from_profile(self, profile_id: int) -> bool:
        """Remove the saved proxy selection for a profile.

        Args:
            profile_id: Database ID of the profile.

        Returns:
            ``True`` if an assignment was removed; otherwise, ``False``.
        """
        return self._assignment_repo.remove_assignment(profile_id)

    def get_profile_assignment(
        self,
        profile_id: int,
    ) -> ProfileProxyAssignment | None:
        """Return the saved proxy assignment for one profile.

        Args:
            profile_id: Database ID of the profile.

        Returns:
            The assignment record, or ``None`` if no proxy is assigned.
        """
        return self._assignment_repo.get_assignment(profile_id)

    def list_assignments(self) -> Sequence[ProfileProxyAssignment]:
        """Return all saved profile-to-proxy assignments.

        Returns:
            The assignment records currently stored in the repository.
        """
        return self._assignment_repo.list_assignments()

    def to_telethon_proxy(self, proxy: ProxyRecord) -> tuple:
        """Convert a proxy record into Telethon's proxy tuple format.

        Args:
            proxy: Proxy record whose credentials are used for the connection.

        Returns:
            A tuple containing proxy type, host, port, remote-DNS flag, username,
            and password.

        Raises:
            ValueError: If the record has an unsupported proxy type.
        """
        type_map = {
            "socks5": socks.SOCKS5,
            "socks4": socks.SOCKS4,
            "http": socks.HTTP,
        }
        try:
            proxy_type = type_map[proxy.proxy_type.lower()]
        except KeyError as error:
            raise ValueError(f"Unsupported proxy type: {proxy.proxy_type}") from error
        return (
            proxy_type,
            proxy.host,
            proxy.port,
            proxy.rdns,
            reveal_secret(proxy.username) if proxy.username else None,
            reveal_secret(proxy.password) if proxy.password else None,
        )

    async def test_proxy(
        self,
        proxy: ProxyRecord,
        test_url: str = "https://api.telegram.org",
        timeout: float = 10.0,
    ) -> tuple[bool, str]:
        """Check whether an HTTP(S) endpoint is reachable through a proxy.

        This verifies a proxied HTTP(S) connection only; it does not verify that
        Telegram Desktop is using the proxy.

        Args:
            proxy: Proxy configuration to test.
            test_url: HTTP or HTTPS endpoint used for the connectivity check.
            timeout: Maximum connection time in seconds.

        Returns:
            A ``(success, message)`` pair suitable for display in the UI.

        Raises:
            ValueError: If ``test_url`` is invalid or the proxy type is
                unsupported.
        """
        parsed = urlparse(test_url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Proxy test URL must use HTTP or HTTPS.")
        host = parsed.hostname
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        try:
            await asyncio.to_thread(
                self._check_proxy_endpoint,
                proxy,
                host,
                port,
                parsed.scheme == "https",
                timeout,
            )
        except (OSError, socks.ProxyError, ssl.SSLError, TimeoutError) as error:
            message = f"Proxy test failed: {type(error).__name__}"
            self._proxy_repo.record_test_result(proxy.id, False, message)
            return False, message

        message = f"Proxy connection to {host}:{port} succeeded."
        self._proxy_repo.record_test_result(proxy.id, True, message)
        return True, message
