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
