from __future__ import annotations

import socket
import threading

import pytest

from agproxy import proxy


def serve(answer: bytes, captured: list[bytes]) -> tuple[str, int]:
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    host, port = server.getsockname()

    def handle() -> None:
        connection, _ = server.accept()
        with connection:
            captured.append(connection.recv(4096))
            connection.sendall(answer)
        server.close()

    threading.Thread(target=handle, daemon=True).start()
    return host, port


def test_parse_plain_proxy():
    parsed = proxy.parse("http://10.0.0.1:3128")

    assert parsed.host == "10.0.0.1"
    assert parsed.port == 3128
    assert parsed.url == "http://10.0.0.1:3128"


def test_parse_credentials_and_scheme_default():
    parsed = proxy.parse("user:p%40ss@proxy.example:8000")

    assert parsed.username == "user"
    assert parsed.password == "p@ss"
    assert parsed.url == "http://user:p%40ss@proxy.example:8000"


@pytest.mark.parametrize(
    "value",
    [
        "socks5://1.2.3.4:1080",
        "https://1.2.3.4:8443",
        "1.2.3.4",
        "http://1.2.3.4",
        "http://1.2.3.4:8080/path",
    ],
)
def test_parse_rejects_unsupported(value):
    with pytest.raises(proxy.ProxyError):
        proxy.parse(value)


def test_display_hides_password():
    parsed = proxy.parse("http://user:secret@1.2.3.4:8080")

    assert parsed.display == "http://user:***@1.2.3.4:8080"


def test_env_targets_private_variable():
    parsed = proxy.parse("http://user:pass@1.2.3.4:8080")

    environment = proxy.env(parsed)

    assert environment["AG_LS_PROXY"] == "http://user:pass@1.2.3.4:8080"
    assert "127.0.0.1" in environment["NO_PROXY"]


def test_check_accepts_established_tunnel():
    captured: list[bytes] = []
    host, port = serve(b"HTTP/1.1 200 Connection established\r\n\r\n", captured)

    status = proxy.check(proxy.Proxy(host=host, port=port), timeout=5)

    assert status == 200
    assert captured[0].startswith(b"CONNECT daily-cloudcode-pa.googleapis.com:443")


def test_check_sends_basic_auth():
    captured: list[bytes] = []
    host, port = serve(b"HTTP/1.1 200 OK\r\n\r\n", captured)

    proxy.check(proxy.Proxy(host=host, port=port, username="u", password="p"), timeout=5)

    assert b"Proxy-Authorization: Basic dTpw" in captured[0]


def test_check_reports_refusal():
    captured: list[bytes] = []
    host, port = serve(b"HTTP/1.1 407 Proxy Authentication Required\r\n\r\n", captured)

    assert proxy.check(proxy.Proxy(host=host, port=port), timeout=5) == 407


def test_check_raises_on_dead_proxy():
    parsed = proxy.Proxy(host="127.0.0.1", port=9)

    with pytest.raises(proxy.ProxyError, match="cannot reach"):
        proxy.check(parsed, timeout=1)
