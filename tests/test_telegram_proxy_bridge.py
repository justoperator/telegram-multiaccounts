"""Tests for the local SOCKS5 bridge used by Telegram Desktop."""

import socket
import socketserver
import threading

import socks

from tdmanager.services.telegram_proxy_bridge import TelegramDesktopProxyBridge


def _recv_exact(connection: socket.socket, length: int) -> bytes:
    data = bytearray()
    while len(data) < length:
        data.extend(connection.recv(length - len(data)))
    return bytes(data)


class _FakeSocksHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        connection = self.request
        connection.settimeout(3)
        version, method_count = _recv_exact(connection, 2)
        _recv_exact(connection, method_count)
        assert version == 5
        connection.sendall(b"\x05\x00")

        version, _command, _reserved, address_type = _recv_exact(connection, 4)
        assert version == 5
        if address_type == 1:
            _recv_exact(connection, 4)
        elif address_type == 3:
            _recv_exact(connection, _recv_exact(connection, 1)[0])
        elif address_type == 4:
            _recv_exact(connection, 16)
        _recv_exact(connection, 2)
        connection.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
        connection.sendall(b"bridge-relay")


class _FakeSocksServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def test_bridge_relays_to_upstream_proxy() -> None:
    """Proxy traffic goes through the upstream SOCKS server and its tunnel."""
    upstream = _FakeSocksServer(("127.0.0.1", 0), _FakeSocksHandler)
    upstream_thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    upstream_thread.start()
    upstream_port = int(upstream.server_address[1])
    bridge = TelegramDesktopProxyBridge(
        (socks.SOCKS5, "127.0.0.1", upstream_port, True, None, None),
        profile_id=1,
    )

    try:
        with socket.create_connection(("127.0.0.1", bridge.port), timeout=3) as client:
            client.settimeout(3)
            client.sendall(b"\x05\x01\x02")
            assert _recv_exact(client, 2) == b"\x05\xff"

        with socket.create_connection(("127.0.0.1", bridge.port), timeout=3) as client:
            client.settimeout(3)
            client.sendall(b"\x05\x01\x00")
            assert _recv_exact(client, 2) == b"\x05\x00"
            client.sendall(
                b"\x05\x01\x00\x03\x0bexample.org" + (443).to_bytes(2, "big")
            )
            reply = _recv_exact(client, 10)
            assert reply[:2] == b"\x05\x00"
            assert _recv_exact(client, len(b"bridge-relay")) == b"bridge-relay"
    finally:
        bridge.close()
        upstream.shutdown()
        upstream.server_close()
        upstream_thread.join(timeout=3)
