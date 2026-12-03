"""Loopback SOCKS5 bridge for Telegram Desktop proxy deep links."""

import select
import socket
import socketserver
import threading
from urllib.parse import urlencode

import socks

ProxyConfig = tuple[int, str, int, bool, str | None, str | None]


class _ThreadedSocksServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        proxy_config: ProxyConfig,
    ) -> None:
        self.proxy_config = proxy_config
        super().__init__(address, _SocksBridgeHandler)


class _SocksBridgeHandler(socketserver.BaseRequestHandler):
    """Accept local SOCKS5 clients and tunnel their TCP streams."""

    def handle(self) -> None:
        client = self.request
        client.settimeout(15)
        try:
            if not self._negotiate(client):
                return

            target_host, target_port = self._read_connect_target(client)
            if target_host is None:
                return

            remote = socks.socksocket()
            try:
                remote.set_proxy(*self.server.proxy_config)
                remote.settimeout(15)
                remote.connect((target_host, target_port))
            except (OSError, socks.ProxyError, UnicodeError, ValueError):
                self._send_reply(client, 5)
                remote.close()
                return

            remote.settimeout(None)
            try:
                client.sendall(b"\x05\x00\x00\x01\x00\x00\x00\x00\x00\x00")
                client.settimeout(None)
                self._relay(client, remote)
            except OSError:
                return
            finally:
                remote.close()
        except (OSError, socks.ProxyError, UnicodeError, ValueError):
            self._send_reply(client, 5)

    def _negotiate(self, client: socket.socket) -> bool:
        greeting = self._recv_exact(client, 2)
        version, method_count = greeting
        methods = self._recv_exact(client, method_count)
        if version != 5 or 0 not in methods:
            client.sendall(b"\x05\xff")
            return False
        client.sendall(b"\x05\x00")
        return True
