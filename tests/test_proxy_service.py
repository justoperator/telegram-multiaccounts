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


def test_proxy_test_uses_a_real_endpoint_check_without_applying_proxy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test connectivity independently from a profile's saved assignment."""
    service, repository = create_service(tmp_path)
    proxy = service.add_proxy("Synthetic proxy", "socks5", "127.0.0.1", 1080)
    checked: list[tuple[str, int, bool]] = []

    def check(
        _proxy,
        host: str,
        port: int,
        use_tls: bool,
        _timeout: float,
    ) -> None:
        checked.append((host, port, use_tls))

    monkeypatch.setattr(service, "_check_proxy_endpoint", check)

    success, message = asyncio.run(service.test_proxy(proxy))

    assert success is True
    assert "succeeded" in message
    assert checked == [("api.telegram.org", 443, True)]
    assert repository.get_proxy(proxy.id).test_result == message


def test_test_all_proxies_checks_each_saved_proxy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Run one batch operation over all saved proxy definitions."""
    service, _ = create_service(tmp_path)
    service.add_proxy("First", "socks5", "first.test", 1080)
    service.add_proxy("Second", "http", "second.test", 8080)
    checked: list[str] = []

    async def fake_test(proxy):
        checked.append(proxy.host)
        return proxy.host == "first.test", "synthetic result"

    monkeypatch.setattr(service, "test_proxy", fake_test)
    results = asyncio.run(service.test_all_proxies(concurrency=2))

    assert set(checked) == {"first.test", "second.test"}
    assert {name: success for name, success, _ in results} == {
        "First": True,
        "Second": False,
    }


def test_test_all_proxies_rejects_nonpositive_concurrency(
    tmp_path: Path,
) -> None:
    """Require a usable concurrency bound for batch proxy tests."""
    service, _ = create_service(tmp_path)

    with pytest.raises(ValueError, match="Concurrency"):
        asyncio.run(service.test_all_proxies(concurrency=0))
