import json
import struct
from pathlib import Path

import pytest

from fplab.tls import (
    ClientHelloError,
    handshake_bytes_needed,
    is_grease,
    parse_client_hello,
)

FIXTURES = Path(__file__).parent / "fixtures"


def build_client_hello(
    ciphers: list[int],
    extensions: list[tuple[int, bytes]],
    legacy_version: int = 0x0303,
) -> bytes:
    """Build a minimal TLS record carrying a ClientHello."""
    exts = b"".join(struct.pack("!HH", t, len(d)) + d for t, d in extensions)
    body = (
        struct.pack("!H", legacy_version)
        + b"\x00" * 32  # random
        + b"\x00"  # empty session id
        + struct.pack("!H", 2 * len(ciphers))
        + b"".join(struct.pack("!H", c) for c in ciphers)
        + b"\x01\x00"  # compression: null
        + struct.pack("!H", len(exts))
        + exts
    )
    handshake = b"\x01" + len(body).to_bytes(3, "big") + body
    return b"\x16\x03\x01" + struct.pack("!H", len(handshake)) + handshake


def sni(name: str) -> tuple[int, bytes]:
    entry = b"\x00" + struct.pack("!H", len(name)) + name.encode()
    return 0x0000, struct.pack("!H", len(entry)) + entry


def alpn(*protocols: str) -> tuple[int, bytes]:
    items = b"".join(bytes([len(p)]) + p.encode("latin-1") for p in protocols)
    return 0x0010, struct.pack("!H", len(items)) + items


def u16_list_ext(ext_type: int, values: list[int], len_bytes: int = 2) -> tuple[int, bytes]:
    payload = b"".join(struct.pack("!H", v) for v in values)
    prefix = len(payload).to_bytes(len_bytes, "big")
    return ext_type, prefix + payload


@pytest.mark.parametrize("name", ["requests", "curl_cffi-chrome", "curl_cffi-firefox"])
def test_ja4_matches_independent_reference(name):
    """Real ClientHellos whose JA4 was confirmed by tls.peet.ws."""
    fixture = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    hello = parse_client_hello(bytes.fromhex(fixture["client_hello_hex"]))
    assert hello.ja4() == fixture["expected_ja4"]


def test_grease_values():
    assert all(is_grease(v) for v in range(0x0A0A, 0x10000, 0x1010))
    assert not is_grease(0x1301)
    assert not is_grease(0x0A0B)


def test_ja4_ignores_grease_and_sorts():
    grease = 0x2A2A
    record = build_client_hello(
        ciphers=[grease, 0x1302, 0x1301],
        extensions=[
            (grease, b""),
            sni("example.com"),
            alpn("h2", "http/1.1"),
            u16_list_ext(0x002B, [grease, 0x0304, 0x0303], len_bytes=1),
            u16_list_ext(0x000D, [0x0403, 0x0804]),
        ],
    )
    hello = parse_client_hello(record)
    a, b, c = hello.ja4().split("_")
    # TLS 1.3, SNI present, 2 ciphers, 4 extensions (GREASE removed), ALPN "h2".
    assert a == "t13d0204h2"
    assert hello.sni == "example.com"
    assert hello.ja4_raw() == "t13d0204h2_1301,1302_000d,002b_0403,0804"
    assert len(b) == len(c) == 12


def test_ja4_without_sni_or_alpn():
    record = build_client_hello(ciphers=[0x1301], extensions=[u16_list_ext(0x000A, [0x001D])])
    a = parse_client_hello(record).ja4().split("_")[0]
    assert a == "t12i010100"


def test_ja3_string_drops_grease():
    record = build_client_hello(
        ciphers=[0x0A0A, 0x1301],
        extensions=[(0x0A0A, b""), u16_list_ext(0x000A, [0x0A0A, 0x001D]), (0x000B, b"\x01\x00")],
    )
    assert parse_client_hello(record).ja3_string() == "771,4865,10-11,29,0"


def test_client_hello_split_across_two_records():
    record = build_client_hello(ciphers=[0x1301], extensions=[sni("a.test")])
    handshake = record[5:]
    first, second = handshake[:20], handshake[20:]
    split = (
        b"\x16\x03\x01" + struct.pack("!H", len(first)) + first
        + b"\x16\x03\x01" + struct.pack("!H", len(second)) + second
    )
    assert handshake_bytes_needed(split[:-1]) is None
    assert handshake_bytes_needed(split) == len(split)
    assert parse_client_hello(split).sni == "a.test"


def test_truncated_and_non_tls_input():
    record = build_client_hello(ciphers=[0x1301], extensions=[])
    assert handshake_bytes_needed(record[:10]) is None
    with pytest.raises(ClientHelloError):
        parse_client_hello(record[:-3])
    with pytest.raises(ClientHelloError):
        handshake_bytes_needed(b"GET / HTTP/1.1\r\n\r\n")
