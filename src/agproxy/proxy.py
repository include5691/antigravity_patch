from __future__ import annotations

import base64
import socket
from dataclasses import dataclass
from urllib.parse import quote, unquote, urlsplit

GATE_HOSTS = (
    "cloudcode-pa.googleapis.com",
    "daily-cloudcode-pa.googleapis.com",
    "aicode.googleapis.com",
)


class ProxyError(Exception):
    pass


@dataclass(frozen=True)
class Proxy:
    host: str
    port: int
    username: str | None = None
    password: str | None = None

    @property
    def url(self) -> str:
        credentials = ""
        if self.username is not None:
            user = quote(self.username, safe="-._~")
            secret = quote(self.password or "", safe="-._~")
            credentials = f"{user}:{secret}@"
        return f"http://{credentials}{self.host}:{self.port}"

    @property
    def display(self) -> str:
        if self.username is None:
            return f"http://{self.host}:{self.port}"
        user = quote(self.username, safe="-._~")
        return f"http://{user}:***@{self.host}:{self.port}"

    @property
    def auth_header(self) -> str | None:
        if self.username is None:
            return None
        raw = f"{self.username}:{self.password or ''}".encode()
        return "Basic " + base64.b64encode(raw).decode()


def parse(raw: str) -> Proxy:
    value = raw.strip()
    if not value:
        raise ProxyError("proxy address is empty")
    if "://" not in value:
        value = "http://" + value

    parts = urlsplit(value)
    if parts.scheme != "http":
        raise ProxyError(f"only http:// proxies are supported, got {parts.scheme}://")
    if not parts.hostname:
        raise ProxyError("proxy host is missing")
    if parts.port is None:
        raise ProxyError("proxy port is missing")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ProxyError("proxy address must be host:port only, without a path")

    return Proxy(
        host=parts.hostname,
        port=parts.port,
        username=unquote(parts.username) if parts.username is not None else None,
        password=unquote(parts.password) if parts.password is not None else None,
    )


def env(proxy: Proxy) -> dict[str, str]:
    return {
        "AG_LS_PROXY": proxy.url,
        "NO_PROXY": "localhost,127.0.0.1",
        "no_proxy": "localhost,127.0.0.1",
    }


def check(proxy: Proxy, host: str = GATE_HOSTS[1], port: int = 443, timeout: float = 8.0) -> int:
    request = f"CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}:{port}\r\n"
    header = proxy.auth_header
    if header:
        request += f"Proxy-Authorization: {header}\r\n"
    request += "\r\n"

    try:
        with socket.create_connection((proxy.host, proxy.port), timeout=timeout) as sock:
            sock.sendall(request.encode())
            response = b""
            while b"\r\n" not in response:
                chunk = sock.recv(1024)
                if not chunk:
                    break
                response += chunk
    except OSError as error:
        raise ProxyError(f"cannot reach {proxy.host}:{proxy.port}: {error}") from error

    line = response.split(b"\r\n", 1)[0].decode("latin-1", "replace")
    parts = line.split()
    if len(parts) < 2 or not parts[1].isdigit():
        raise ProxyError(f"unexpected proxy answer: {line or 'empty'}")
    return int(parts[1])
