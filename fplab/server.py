"""HTTPS server that records how each client looks on the wire and in JavaScript.

For every connection it records the TLS ClientHello (JA3/JA4), the HTTP/2
fingerprint (Akamai format) or the HTTP/1.1 header order, and, for browsers,
the JavaScript signals posted back by the served page.

Run:  python -m fplab.server --port 8443
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import socket
import socketserver
import ssl
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import h2.config
import h2.connection
import h2.events

from .certs import ensure_cert
from .http2 import parse_client_frames
from .page import render
from .tls import ClientHelloError, handshake_bytes_needed, parse_client_hello

ROOT = Path(__file__).resolve().parent.parent
REASONS = {200: "OK", 204: "No Content", 400: "Bad Request", 404: "Not Found"}


def _label(value: str) -> str:
    cleaned = "".join(ch for ch in value if ch.isalnum() or ch in "-_.")
    return cleaned[:60] or "unlabeled"


class Store:
    """Keeps one JSON file per client label (the latest run wins)."""

    def __init__(self, out_dir: Path):
        self.out_dir = out_dir
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.records: dict[str, dict] = {}

    def new_record(self, client: str, connection: dict, request: dict) -> str:
        token = uuid.uuid4().hex
        record = {
            "client": client,
            "captured_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "connection": connection,
            "request": request,
            "browser": None,
        }
        with self.lock:
            self.records[token] = record
            self._write(record)
        return token

    def add_signals(self, token: str, signals: dict) -> bool:
        with self.lock:
            record = self.records.get(token)
            if record is None:
                return False
            record["browser"] = signals
            self._write(record)
        return True

    def _write(self, record: dict) -> None:
        path = self.out_dir / f"{record['client']}.json"
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")


class Handler(socketserver.BaseRequestHandler):
    server: "LabServer"

    # ---- TLS ---------------------------------------------------------------
    def _peek_client_hello(self, sock: socket.socket) -> bytes:
        """Read the ClientHello without consuming it, so TLS can still use it."""
        deadline = time.monotonic() + 5
        data = b""
        while time.monotonic() < deadline:
            data = sock.recv(65536, socket.MSG_PEEK)
            if not data:
                return b""
            try:
                needed = handshake_bytes_needed(data)
            except ClientHelloError:
                return data
            if needed is not None:
                return data[:needed]
            time.sleep(0.005)
        return data

    def handle(self) -> None:
        sock: socket.socket = self.request
        sock.settimeout(15)
        try:
            raw = self._peek_client_hello(sock)
        except OSError:
            return
        try:
            tls_info = parse_client_hello(raw).to_dict()
            tls_info["client_hello_hex"] = raw.hex()
        except ClientHelloError as exc:
            tls_info = {"error": str(exc)}
        try:
            tls_sock = self.server.ssl_ctx.wrap_socket(sock, server_side=True)
        except (ssl.SSLError, OSError):
            return
        connection = {
            "tls": tls_info,
            "alpn_negotiated": tls_sock.selected_alpn_protocol(),
            "tls_version_negotiated": tls_sock.version(),
            "cipher_negotiated": (tls_sock.cipher() or [None])[0],
        }
        try:
            if connection["alpn_negotiated"] == "h2":
                self._serve_h2(tls_sock, connection)
            else:
                self._serve_h1(tls_sock, connection)
        except (OSError, ssl.SSLError):
            pass
        finally:
            try:
                tls_sock.close()
            except OSError:
                pass

    # ---- routing -----------------------------------------------------------
    def _route(
        self, method: str, target: str, body: bytes, connection: dict, request: dict
    ) -> tuple[int, str, bytes]:
        url = urlsplit(target)
        client = _label(parse_qs(url.query).get("client", ["unlabeled"])[0])
        if method == "GET" and url.path == "/":
            token = self.server.store.new_record(client, connection, request)
            return 200, "text/html; charset=utf-8", render(token, client)
        if method == "POST" and url.path == "/collect":
            try:
                payload = json.loads(body)
                ok = self.server.store.add_signals(payload["token"], payload["signals"])
            except (ValueError, KeyError, TypeError):
                return 400, "text/plain", b"bad payload"
            return (204, "text/plain", b"") if ok else (404, "text/plain", b"unknown token")
        return 404, "text/plain", b"not found"

    # ---- HTTP/1.1 ----------------------------------------------------------
    def _serve_h1(self, sock: ssl.SSLSocket, connection: dict) -> None:
        buf = b""
        while True:
            while b"\r\n\r\n" not in buf:
                chunk = sock.recv(65536)
                if not chunk:
                    return
                buf += chunk
            head, buf = buf.split(b"\r\n\r\n", 1)
            lines = head.decode("latin-1").split("\r\n")
            method, target, version = lines[0].split(" ", 2)
            headers = []
            for line in lines[1:]:
                name, _, value = line.partition(":")
                headers.append((name, value.strip()))
            length = int(next((v for k, v in headers if k.lower() == "content-length"), "0"))
            while len(buf) < length:
                chunk = sock.recv(65536)
                if not chunk:
                    return
                buf += chunk
            body, buf = buf[:length], buf[length:]
            request = {
                "protocol": version,
                "method": method,
                "header_order": [k for k, _ in headers],
                "headers": headers,
            }
            status, ctype, payload = self._route(method, target, body, connection, request)
            keep_alive = not any(
                k.lower() == "connection" and v.lower() == "close" for k, v in headers
            )
            head_out = (
                f"HTTP/1.1 {status} {REASONS.get(status, '')}\r\n"
                f"Content-Type: {ctype}\r\n"
                f"Content-Length: {len(payload)}\r\n"
                f"Connection: {'keep-alive' if keep_alive else 'close'}\r\n\r\n"
            )
            sock.sendall(head_out.encode() + payload)
            if not keep_alive:
                return

    # ---- HTTP/2 ------------------------------------------------------------
    def _serve_h2(self, sock: ssl.SSLSocket, connection: dict) -> None:
        conn = h2.connection.H2Connection(
            config=h2.config.H2Configuration(client_side=False, header_encoding="utf-8")
        )
        conn.initiate_connection()
        sock.sendall(conn.data_to_send())
        raw = b""
        fingerprint = None
        streams: dict[int, dict] = {}

        def respond(stream_id: int) -> None:
            info = streams.pop(stream_id)
            headers = info["headers"]
            pseudo = dict((k, v) for k, v in headers if k.startswith(":"))
            request = {
                "protocol": "HTTP/2",
                "method": pseudo.get(":method"),
                "header_order": [k for k, _ in headers],
                "headers": headers,
            }
            status, ctype, payload = self._route(
                pseudo.get(":method", ""), pseudo.get(":path", "/"), info["body"],
                connection, request,
            )
            response_headers = [
                (":status", str(status)),
                ("content-type", ctype),
                ("content-length", str(len(payload))),
            ]
            if payload:
                conn.send_headers(stream_id, response_headers)
                conn.send_data(stream_id, payload, end_stream=True)
            else:
                conn.send_headers(stream_id, response_headers, end_stream=True)

        while True:
            data = sock.recv(65536)
            if not data:
                return
            if fingerprint is None:
                raw += data
                fingerprint = parse_client_frames(raw)
                if fingerprint is not None:
                    connection["http2"] = fingerprint.to_dict()
            for event in conn.receive_data(data):
                if isinstance(event, h2.events.RequestReceived):
                    streams[event.stream_id] = {"headers": list(event.headers), "body": b""}
                    if event.stream_ended:
                        respond(event.stream_id)
                elif isinstance(event, h2.events.DataReceived):
                    if event.stream_id in streams:
                        streams[event.stream_id]["body"] += event.data
                    conn.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                elif isinstance(event, h2.events.StreamEnded):
                    if event.stream_id in streams:
                        respond(event.stream_id)
                elif isinstance(event, h2.events.ConnectionTerminated):
                    sock.sendall(conn.data_to_send())
                    return
            out = conn.data_to_send()
            if out:
                sock.sendall(out)


class LabServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address: tuple[str, int], out_dir: Path, cert_dir: Path):
        cert, key = ensure_cert(cert_dir)
        self.ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ssl_ctx.load_cert_chain(cert, key)
        self.ssl_ctx.set_alpn_protocols(["h2", "http/1.1"])
        self.store = Store(out_dir)
        super().__init__(address, Handler)


def start_in_thread(
    port: int = 8443, out_dir: Path | None = None, cert_dir: Path | None = None
) -> LabServer:
    server = LabServer(
        ("127.0.0.1", port),
        out_dir or ROOT / "results" / "raw",
        cert_dir or ROOT / "certs",
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=8443)
    parser.add_argument("--out", type=Path, default=ROOT / "results" / "raw")
    args = parser.parse_args()
    server = LabServer(("127.0.0.1", args.port), args.out, ROOT / "certs")
    print(f"fingerprint-lab listening on https://localhost:{args.port}/?client=<name>", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
