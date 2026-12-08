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
# WIP: initial draft implementation
