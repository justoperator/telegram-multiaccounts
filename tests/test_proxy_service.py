"""Tests for local proxy management and credential protection."""

import asyncio
import os
from pathlib import Path

import pytest

from tdmanager.database.engine import Database
from tdmanager.database.repositories import (
    ProfileProxyAssignmentRepository,
    ProxyRepository,
)
from tdmanager.services.proxy_service import ProxyService


def create_service(tmp_path: Path) -> tuple[ProxyService, ProxyRepository]:
    """Create isolated proxy repositories for synthetic test values."""
    database = Database(tmp_path / "database.sqlite")
    repository = ProxyRepository(database)
    return (
        ProxyService(repository, ProfileProxyAssignmentRepository(database)),
        repository,
    )


@pytest.mark.skipif(os.name != "nt", reason="DPAPI is available only on Windows")
def test_proxy_credentials_are_encrypted_in_storage_and_hidden_from_lists(
    tmp_path: Path,
) -> None:
    """Keep proxy credentials protected at rest and absent from list results."""
    service, repository = create_service(tmp_path)
    added = service.add_proxy(
        "Synthetic proxy",
        "socks5",
        "127.0.0.1",
        1080,
        "synthetic-user",
        "synthetic-password",
    )

    stored = repository.get_proxy(added.id)
    assert stored is not None
    assert stored.username.startswith("dpapi:v1:")
    assert stored.password.startswith("dpapi:v1:")
    assert service.list_proxies()[0].username is None
    assert service.list_proxies()[0].password is None

    revealed = service.get_proxy(added.id)
    assert revealed is not None
    assert revealed.username == "synthetic-user"
    assert revealed.password == "synthetic-password"
# WIP: initial draft implementation
