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

    def _read_connect_target(
        self,
        client: socket.socket,
    ) -> tuple[str | None, int]:
        version, command, _reserved, address_type = self._recv_exact(client, 4)
        if version != 5 or command != 1:
            self._send_reply(client, 7)
            return None, 0

        if address_type == 1:
            target_host = socket.inet_ntop(
                socket.AF_INET,
                self._recv_exact(client, 4),
            )
        elif address_type == 3:
            hostname_length = self._recv_exact(client, 1)[0]
            if not hostname_length:
                self._send_reply(client, 8)
                return None, 0
            target_host = self._recv_exact(client, hostname_length).decode("idna")
        elif address_type == 4:
            target_host = socket.inet_ntop(
                socket.AF_INET6,
                self._recv_exact(client, 16),
            )
        else:
            self._send_reply(client, 8)
            return None, 0

        target_port = int.from_bytes(self._recv_exact(client, 2), "big")
        if target_port == 0:
            self._send_reply(client, 1)
            return None, 0
        return target_host, target_port

    @staticmethod
    def _recv_exact(client: socket.socket, length: int) -> bytes:
        data = bytearray()
        while len(data) < length:
            chunk = client.recv(length - len(data))
            if not chunk:
                raise ConnectionError("SOCKS5 client closed the connection.")
            data.extend(chunk)
        return bytes(data)

    @staticmethod
    def _send_reply(client: socket.socket, code: int) -> None:
        try:
            client.sendall(
                b"\x05" + bytes([code]) + b"\x00\x01\x00\x00\x00\x00\x00\x00"
            )
        except OSError:
            pass

    @staticmethod
    def _relay(client: socket.socket, remote: socket.socket) -> None:
        active = {client, remote}
        while active:
            readable, _, _ = select.select(active, [], [], 90)
            if not readable:
                return
            for source in readable:
                destination = remote if source is client else client
                try:
                    data = source.recv(65536)
                    if not data:
                        active.remove(source)
                        destination.shutdown(socket.SHUT_WR)
                    else:
                        destination.sendall(data)
                except OSError:
                    return


class TelegramDesktopProxyBridge:
    """Expose an upstream proxy as a local SOCKS5 endpoint."""

    _PORT_RANGE_START = 20000
    _PORT_RANGE_SIZE = 40000
    _PORT_ATTEMPTS = 64

    def __init__(self, proxy_config: ProxyConfig, profile_id: int) -> None:
        """Bind a loopback port and start its proxy bridge thread."""
        self._proxy_config = proxy_config
        self._server = self._bind_server(profile_id)
        self.port = int(self._server.server_address[1])
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name=f"telegram-proxy-{profile_id}",
            daemon=True,
        )
        self._thread.start()
        self._closed = False

    def _bind_server(self, profile_id: int) -> _ThreadedSocksServer:
        start = profile_id % self._PORT_RANGE_SIZE
        last_error: OSError | None = None
        for offset in range(self._PORT_ATTEMPTS):
            port = self._PORT_RANGE_START + ((start + offset) % self._PORT_RANGE_SIZE)
            try:
                return _ThreadedSocksServer(
                    ("127.0.0.1", port),
                    self._proxy_config,
                )
            except OSError as error:
                last_error = error
        raise OSError(
            "Could not reserve a local proxy port for this Telegram profile."
        ) from last_error

    @property
    def deep_link(self) -> str:
        """Return the Telegram Desktop link that adds the local SOCKS5 proxy."""
        query = urlencode(
            {
                "server": "127.0.0.1",
                "port": self.port,
            }
        )
        return f"tg://socks?{query}"

    def close(self) -> None:
        """Stop the local server and release its loopback port."""
        if self._closed:
            return
        self._closed = True
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=3)
