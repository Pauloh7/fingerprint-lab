"""Passive HTTP/2 fingerprint (Akamai format) from the client's first frames.

Format: ``SETTINGS|WINDOW_UPDATE|PRIORITY|PSEUDO_HEADER_ORDER``
Reference: Akamai, "Passive Fingerprinting of HTTP/2 Clients" (Black Hat EU 2017).
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from hpack import Decoder

PREFACE = b"PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n"

FRAME_DATA = 0x0
FRAME_HEADERS = 0x1
FRAME_PRIORITY = 0x2
FRAME_SETTINGS = 0x4
FRAME_WINDOW_UPDATE = 0x8
FRAME_CONTINUATION = 0x9

FLAG_ACK = 0x1
FLAG_END_HEADERS = 0x4
FLAG_PADDED = 0x8
FLAG_PRIORITY = 0x20

SETTING_NAMES = {
    1: "HEADER_TABLE_SIZE",
    2: "ENABLE_PUSH",
    3: "MAX_CONCURRENT_STREAMS",
    4: "INITIAL_WINDOW_SIZE",
    5: "MAX_FRAME_SIZE",
    6: "MAX_HEADER_LIST_SIZE",
    8: "ENABLE_CONNECT_PROTOCOL",
    9: "NO_RFC7540_PRIORITIES",
}


@dataclass
class H2Fingerprint:
    settings: list[tuple[int, int]] = field(default_factory=list)
    window_update: int | None = None
    priorities: list[tuple[int, int, int, int]] = field(default_factory=list)
    headers: list[tuple[str, str]] = field(default_factory=list)  # first request, in order
    headers_priority: tuple[int, int, int] | None = None  # exclusive, depends_on, weight

    def pseudo_header_order(self) -> str:
        return ",".join(name[1] for name, _ in self.headers if name.startswith(":"))

    def akamai(self) -> str:
        settings = ";".join(f"{k}:{v}" for k, v in self.settings)
        window = str(self.window_update) if self.window_update is not None else "00"
        prio = (
            ",".join(f"{s}:{e}:{d}:{w}" for s, e, d, w in self.priorities)
            if self.priorities
            else "0"
        )
        return f"{settings}|{window}|{prio}|{self.pseudo_header_order()}"

    def to_dict(self) -> dict:
        return {
            "akamai_fingerprint": self.akamai(),
            "settings": [
                {"id": k, "name": SETTING_NAMES.get(k, "UNKNOWN"), "value": v}
                for k, v in self.settings
            ],
            "connection_window_update": self.window_update,
            "priority_frames": self.priorities,
            "headers_frame_priority": self.headers_priority,
            "pseudo_header_order": self.pseudo_header_order(),
            "header_order": [name for name, _ in self.headers],
            "headers": self.headers,
        }


def _iter_frames(data: bytes):
    pos = 0
    while pos + 9 <= len(data):
        length = int.from_bytes(data[pos : pos + 3], "big")
        ftype = data[pos + 3]
        flags = data[pos + 4]
        stream = struct.unpack_from("!I", data, pos + 5)[0] & 0x7FFFFFFF
        if pos + 9 + length > len(data):
            return
        yield ftype, flags, stream, data[pos + 9 : pos + 9 + length]
        pos += 9 + length


def parse_client_frames(data: bytes) -> H2Fingerprint | None:
    """Read the client's frames up to its first complete HEADERS block.

    ``data`` is everything the client sent after the TLS handshake, starting
    with the connection preface. Returns None until the first request's
    headers have fully arrived.
    """
    if not data.startswith(PREFACE):
        return None
    fp = H2Fingerprint()
    seen_settings = False
    block = b""
    block_stream = None
    for ftype, flags, stream, payload in _iter_frames(data[len(PREFACE) :]):
        if ftype == FRAME_SETTINGS and not flags & FLAG_ACK and not seen_settings:
            seen_settings = True
            for i in range(0, len(payload) - len(payload) % 6, 6):
                ident, value = struct.unpack_from("!HI", payload, i)
                fp.settings.append((ident, value))
        elif ftype == FRAME_WINDOW_UPDATE and stream == 0 and fp.window_update is None:
            fp.window_update = struct.unpack_from("!I", payload)[0] & 0x7FFFFFFF
        elif ftype == FRAME_PRIORITY and block_stream is None:
            dep_raw, weight = struct.unpack_from("!IB", payload)
            fp.priorities.append((stream, dep_raw >> 31, dep_raw & 0x7FFFFFFF, weight + 1))
        elif ftype == FRAME_HEADERS and block_stream is None:
            pos = 0
            pad = 0
            if flags & FLAG_PADDED:
                pad = payload[0]
                pos = 1
            if flags & FLAG_PRIORITY:
                dep_raw, weight = struct.unpack_from("!IB", payload, pos)
                fp.headers_priority = (dep_raw >> 31, dep_raw & 0x7FFFFFFF, weight + 1)
                pos += 5
            block = payload[pos : len(payload) - pad]
            block_stream = stream
            if flags & FLAG_END_HEADERS:
                break
        elif ftype == FRAME_CONTINUATION and stream == block_stream:
            block += payload
            if flags & FLAG_END_HEADERS:
                break
    else:
        return None
    fp.headers = [(k, v) for k, v in Decoder().decode(block)]
    return fp
