"""Tests for supported synthetic proxy import formats."""

import pytest

from tdmanager.services.proxy_import_service import ProxyImportService


@pytest.fixture
def importer() -> ProxyImportService:
    return ProxyImportService()


def test_imports_proxy_url_and_url_without_protocol(
    importer: ProxyImportService,
) -> None:
    """Parse credentialed URLs and common host:port:user:password rows."""
    url_proxy = importer.parse_text("socks5://user:pass@proxy.test:1080")[0]
    plain_proxy = importer.parse_text("proxy.test:8080:other:secret")[0]

    assert (url_proxy.proxy_type, url_proxy.host, url_proxy.port) == (
        "socks5",
        "proxy.test",
        1080,
    )
    assert (url_proxy.username, url_proxy.password) == ("user", "pass")
    assert (plain_proxy.host, plain_proxy.port) == ("proxy.test", 8080)
    assert (plain_proxy.username, plain_proxy.password) == ("other", "secret")


def test_imports_bash_curl_command_with_proxy_credentials(
    importer: ProxyImportService,
) -> None:
    """Read proxy and authentication flags from a cURL command."""
    proxy = importer.parse_text(
        "curl -x socks5h://proxy.test:1080 -U 'alice:secret' https://example.test"
    )[0]

    assert proxy.proxy_type == "socks5"
    assert proxy.host == "proxy.test"
    assert proxy.username == "alice"
    assert proxy.password == "secret"
    assert proxy.rdns is True


def test_imports_proxy_text_and_headered_csv(importer: ProxyImportService) -> None:
    """Accept newline-delimited proxy lists and named CSV columns."""
    text_proxies = importer.parse_text(
        "# comment\nsocks4://one.test:1080\nhttp://two.test:8080"
    )
    csv_proxy = importer.parse_text(
        "name,protocol,ip,port,user,password\nOffice,http,proxy.test,3128,alice,secret",
        ".csv",
    )[0]

    assert [proxy.proxy_type for proxy in text_proxies] == ["socks4", "http"]
    assert csv_proxy.name == "Office"
    assert csv_proxy.host == "proxy.test"
    assert csv_proxy.username == "alice"
