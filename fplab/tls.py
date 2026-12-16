"""Parse a raw TLS ClientHello and compute JA3 / JA4 fingerprints.

JA3: https://github.com/salesforce/ja3
JA4: https://github.com/FoxIO-LLC/ja4/blob/main/technical_details/JA4.md
"""

from __future__ import annotations

import hashlib
import struct
from dataclasses import dataclass, field

HANDSHAKE_RECORD = 0x16
CLIENT_HELLO = 0x01

EXT_SNI = 0x0000
EXT_SUPPORTED_GROUPS = 0x000A
EXT_EC_POINT_FORMATS = 0x000B
EXT_SIGNATURE_ALGORITHMS = 0x000D
EXT_ALPN = 0x0010
EXT_SUPPORTED_VERSIONS = 0x002B
EXT_KEY_SHARE = 0x0033

TLS_VERSION_LABELS = {
    0x0304: "13",
    0x0303: "12",
    0x0302: "11",
    0x0301: "10",
    0x0300: "s3",
}


class ClientHelloError(ValueError):
    """The bytes are not a complete, well-formed TLS ClientHello."""


def is_grease(value: int) -> bool:
    """GREASE values (RFC 8701): 0x0a0a, 0x1a1a, ... 0xfafa."""
    return (value & 0x0F0F) == 0x0A0A and (value >> 8) == (value & 0xFF)


@dataclass
class ClientHello:
    legacy_version: int
    cipher_suites: list[int]
    extensions: list[int]  # in the order the client sent them, GREASE included
    supported_groups: list[int] = field(default_factory=list)
    ec_point_formats: list[int] = field(default_factory=list)
    signature_algorithms: list[int] = field(default_factory=list)
    alpn: list[str] = field(default_factory=list)
    supported_versions: list[int] = field(default_factory=list)
    key_share_groups: list[int] = field(default_factory=list)
    sni: str | None = None

    # ---- JA3 -------------------------------------------------------------
    def ja3_string(self) -> str:
        def dash(values: list[int]) -> str:
            return "-".join(str(v) for v in values if not is_grease(v))

        return ",".join(
            [
                str(self.legacy_version),
                dash(self.cipher_suites),
                dash(self.extensions),
                dash(self.supported_groups),
                dash(self.ec_point_formats),
            ]
        )

    def ja3(self) -> str:
        return hashlib.md5(self.ja3_string().encode()).hexdigest()

    # ---- JA4 -------------------------------------------------------------
    def _tls_version_label(self) -> str:
        versions = [v for v in self.supported_versions if not is_grease(v)]
        version = max(versions) if versions else self.legacy_version
        return TLS_VERSION_LABELS.get(version, "00")

    def _alpn_label(self) -> str:
        if not self.alpn or not self.alpn[0]:
            return "00"
        value = self.alpn[0]
        first, last = value[0], value[-1]
        if first.isascii() and first.isalnum() and last.isascii() and last.isalnum():
            return first + last
        raw = value.encode("latin-1").hex()
        return raw[0] + raw[-1]

    def _ja4_parts(self) -> tuple[str, list[str], list[str], list[str]]:
        ciphers = [f"{c:04x}" for c in self.cipher_suites if not is_grease(c)]
        exts_all = [e for e in self.extensions if not is_grease(e)]
        exts_hashed = sorted(f"{e:04x}" for e in exts_all if e not in (EXT_SNI, EXT_ALPN))
        sigalgs = [f"{s:04x}" for s in self.signature_algorithms if not is_grease(s)]
        ja4_a = (
            "t"
            + self._tls_version_label()
            + ("d" if self.sni else "i")
            + f"{min(len(ciphers), 99):02d}"
            + f"{min(len(exts_all), 99):02d}"
            + self._alpn_label()
        )
        return ja4_a, sorted(ciphers), exts_hashed, sigalgs

    @staticmethod
    def _hash12(text: str) -> str:
        if not text:
            return "000000000000"
        return hashlib.sha256(text.encode()).hexdigest()[:12]

    def ja4(self) -> str:
        ja4_a, ciphers, exts, sigalgs = self._ja4_parts()
        ja4_b = self._hash12(",".join(ciphers))
        c_input = ",".join(exts)
        if sigalgs:
            c_input += "_" + ",".join(sigalgs)
        ja4_c = self._hash12(c_input) if exts else "000000000000"
        return f"{ja4_a}_{ja4_b}_{ja4_c}"

    def ja4_raw(self) -> str:
        """JA4_r: the same fields before hashing, useful to diff two clients."""
        ja4_a, ciphers, exts, sigalgs = self._ja4_parts()
        return f"{ja4_a}_{','.join(ciphers)}_{','.join(exts)}_{','.join(sigalgs)}"

    def to_dict(self) -> dict:
        return {
            "sni": self.sni,
            "alpn_offered": self.alpn,
            "legacy_version": f"0x{self.legacy_version:04x}",
            "supported_versions": [f"0x{v:04x}" for v in self.supported_versions],
            "cipher_suites": [f"0x{c:04x}" for c in self.cipher_suites],
            "extensions": [f"0x{e:04x}" for e in self.extensions],
            "supported_groups": [f"0x{g:04x}" for g in self.supported_groups],
            "key_share_groups": [f"0x{g:04x}" for g in self.key_share_groups],
            "signature_algorithms": [f"0x{s:04x}" for s in self.signature_algorithms],
            "grease": any(is_grease(e) for e in self.extensions),
            "ja3": self.ja3(),
            "ja3_string": self.ja3_string(),
            "ja4": self.ja4(),
            "ja4_r": self.ja4_raw(),
        }


def handshake_bytes_needed(data: bytes) -> int | None:
    """How many bytes of TLS records are needed to hold the whole ClientHello.

    Returns None if ``data`` is still too short to tell. Handles a ClientHello
    split across several handshake records.
    """
    offset = 0
    handshake = b""
    while True:
        if len(data) < offset + 5:
            return None
        if data[offset] != HANDSHAKE_RECORD:
            raise ClientHelloError(f"not a TLS handshake record (type 0x{data[offset]:02x})")
        (record_len,) = struct.unpack_from("!H", data, offset + 3)
        end = offset + 5 + record_len
        if len(data) < end:
            return None
        handshake += data[offset + 5 : end]
        offset = end
        if len(handshake) >= 4:
            hs_len = int.from_bytes(handshake[1:4], "big")
            if len(handshake) >= 4 + hs_len:
                return offset


def _records_to_handshake(data: bytes) -> bytes:
    offset = 0
    handshake = b""
    while offset + 5 <= len(data):
        if data[offset] != HANDSHAKE_RECORD:
            raise ClientHelloError(f"not a TLS handshake record (type 0x{data[offset]:02x})")
        (record_len,) = struct.unpack_from("!H", data, offset + 3)
        handshake += data[offset + 5 : offset + 5 + record_len]
        offset += 5 + record_len
    return handshake


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def take(self, n: int) -> bytes:
        if self.pos + n > len(self.data):
            raise ClientHelloError("truncated ClientHello")
        chunk = self.data[self.pos : self.pos + n]
        self.pos += n
        return chunk

    def u8(self) -> int:
        return self.take(1)[0]

    def u16(self) -> int:
        return struct.unpack("!H", self.take(2))[0]

    def u24(self) -> int:
        return int.from_bytes(self.take(3), "big")

    def vec(self, len_bytes: int) -> bytes:
        n = {1: self.u8, 2: self.u16}[len_bytes]()
        return self.take(n)

    def done(self) -> bool:
        return self.pos >= len(self.data)


def _u16_list(raw: bytes) -> list[int]:
    if len(raw) % 2:
        raise ClientHelloError("odd-length u16 list")
    return [struct.unpack_from("!H", raw, i)[0] for i in range(0, len(raw), 2)]


def parse_client_hello(data: bytes) -> ClientHello:
    """Parse TLS records that carry a ClientHello (as read from the socket)."""
    handshake = _records_to_handshake(data)
    r = _Reader(handshake)
    if r.u8() != CLIENT_HELLO:
        raise ClientHelloError("handshake message is not a ClientHello")
    body = _Reader(r.take(r.u24()))

    legacy_version = body.u16()
    body.take(32)  # random
    body.vec(1)  # session id
    cipher_suites = _u16_list(body.vec(2))
    body.vec(1)  # compression methods

    hello = ClientHello(legacy_version=legacy_version, cipher_suites=cipher_suites, extensions=[])
    if body.done():
        return hello

    exts = _Reader(body.vec(2))
    while not exts.done():
        ext_type = exts.u16()
        ext = _Reader(exts.vec(2))
        hello.extensions.append(ext_type)
        if ext_type == EXT_SNI and ext.data:
            names = _Reader(ext.vec(2))
            while not names.done():
                name_type = names.u8()
                name = names.vec(2)
                if name_type == 0:
                    # SNI carries ASCII A-labels (RFC 6066), never raw Unicode.
                    hello.sni = name.decode("ascii", errors="replace")
        elif ext_type == EXT_SUPPORTED_GROUPS:
            hello.supported_groups = _u16_list(ext.vec(2))
        elif ext_type == EXT_EC_POINT_FORMATS:
            hello.ec_point_formats = list(ext.vec(1))
        elif ext_type == EXT_SIGNATURE_ALGORITHMS:
            hello.signature_algorithms = _u16_list(ext.vec(2))
        elif ext_type == EXT_ALPN:
            protos = _Reader(ext.vec(2))
            while not protos.done():
                hello.alpn.append(protos.vec(1).decode("latin-1"))
        elif ext_type == EXT_SUPPORTED_VERSIONS:
            hello.supported_versions = _u16_list(ext.vec(1))
        elif ext_type == EXT_KEY_SHARE:
            shares = _Reader(ext.vec(2))
            while not shares.done():
                hello.key_share_groups.append(shares.u16())
                shares.vec(2)
    return hello
