"""NEXUSWAVE-NETWORK - announcements between two programs over TLS with a certificate on both sides.

Off unless the configuration file says `enabled: true`. Each side proves who it is with a certificate issued by the
authority of the installation; a certificate that is expired, issued by another authority or missing ends the connection.
The configuration holds only the paths of the files: no certificate or private key belongs in the repository.

    python -m nexuswave_network.transport serve --config server.json
    python -m nexuswave_network.transport send --config node.json

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import argparse
import json
import math
import socket
import ssl
import struct
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

from nexuswave_network.discovery import MAX_DATAGRAM, MSG_TYPE, NODE_ID, SCHEMA_VERSION, build_hello, parse_hello
from nexuswave_network.link import LinkMonitor
from nexuswave_network.policy import check_media_address

_LENGTH = struct.Struct("!I")
_FILES = ("ca_file", "cert_file", "key_file")


class TransportError(Exception):
    """The other side could not be reached, could not be trusted or refused the message."""


@dataclass(frozen=True)
class TransportConfig:
    enabled: bool = False
    node_id: str = ""
    host: str = "127.0.0.1"
    port: int = 18192
    server_name: str = ""
    ca_file: str = ""
    cert_file: str = ""
    key_file: str = ""
    allowed_peers: tuple[str, ...] = ()
    timeout_s: float = 10.0
    max_connections: int = 16

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool:
            raise ValueError("enabled must be true or false")
        for name in ("node_id", "host", "server_name", *_FILES):
            if not isinstance(getattr(self, name), str):
                raise ValueError(f"{name} must be text")
        if type(self.port) is not int or not 0 <= self.port <= 65535:
            raise ValueError(f"port must be a whole number from 0 to 65535: {self.port!r}")
        if (type(self.timeout_s) not in (int, float) or not math.isfinite(self.timeout_s) or self.timeout_s <= 0):
            raise ValueError("timeout_s must be a positive number")
        if type(self.max_connections) is not int or self.max_connections < 1:
            raise ValueError("max_connections must be a whole number, 1 or more")
        if not isinstance(self.allowed_peers, (list, tuple)) or not all(
                isinstance(peer, str) and NODE_ID.fullmatch(peer) for peer in self.allowed_peers):
            raise ValueError("allowed_peers must be a list of node identifiers")
        object.__setattr__(self, "allowed_peers", tuple(self.allowed_peers))
        if self.enabled:
            if NODE_ID.fullmatch(self.node_id) is None:
                raise ValueError("node_id must be the identifier written in the certificate of this side")
            missing = [name for name in _FILES if not getattr(self, name)]
            if missing:
                raise ValueError("missing setting: " + ", ".join(missing))

    def require_enabled(self) -> None:
        if not self.enabled:
            raise TransportError("the transport is off: set enabled to true in the configuration")


def load_transport_config(path: str | Path) -> TransportConfig:
    """Reads the transport settings; unknown keys are refused. Relative file paths start at the folder of the file."""
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the configuration must be a JSON object")
    unknown = sorted(set(data) - {field.name for field in fields(TransportConfig)})
    if unknown:
        raise ValueError("unknown setting: " + ", ".join(unknown))
    for name in _FILES:
        if isinstance(data.get(name), str) and data[name]:
            data[name] = str(path.parent / data[name])
    return TransportConfig(**data)


def _context(config: TransportConfig, protocol: int) -> ssl.SSLContext:
    context = ssl.SSLContext(protocol)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.verify_mode = ssl.CERT_REQUIRED
    try:
        # Only this authority: the public ones of the operating system are never loaded.
        context.load_verify_locations(cafile=config.ca_file)
        # An empty password: a protected key is refused instead of asking for it on the terminal.
        context.load_cert_chain(config.cert_file, config.key_file, password="")
    except (OSError, ssl.SSLError) as error:
        raise TransportError(f"the certificate files cannot be used: {error}") from None
    return context


def server_context(config: TransportConfig) -> ssl.SSLContext:
    """TLS settings of the listening side: it requires a certificate from the caller."""
    return _context(config, ssl.PROTOCOL_TLS_SERVER)


def client_context(config: TransportConfig) -> ssl.SSLContext:
    """TLS settings of the calling side: it checks the certificate and the name of the listener."""
    return _context(config, ssl.PROTOCOL_TLS_CLIENT)


def certificate_names(certificate: dict[str, Any] | None) -> tuple[str, ...]:
    """The DNS names of a verified certificate, as `getpeercert` returns it."""
    return tuple(value for kind, value in (certificate or {}).get("subjectAltName", ()) if kind == "DNS")


def _read_exact(connection: ssl.SSLSocket, size: int, deadline: float) -> bytes:
    data = b""
    while len(data) < size:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("the message took too long")
        connection.settimeout(remaining)
        chunk = connection.recv(size - len(data))
        if not chunk:
            break
        data += chunk
    return data


def _read_frame(connection: ssl.SSLSocket, timeout_s: float) -> bytes | None:
    """One message preceded by its length; None when the other side closed between two messages."""
    deadline = time.monotonic() + timeout_s
    header = _read_exact(connection, _LENGTH.size, deadline)
    if not header:
        return None
    if len(header) != _LENGTH.size:
        raise ValueError("incomplete message")
    (size,) = _LENGTH.unpack(header)
    if not 0 < size <= MAX_DATAGRAM:
        raise ValueError("message length out of range")
    data = _read_exact(connection, size, deadline)
    if len(data) != size:
        raise ValueError("incomplete message")
    return data


def _send_frame(connection: ssl.SSLSocket, data: bytes) -> None:
    connection.sendall(_LENGTH.pack(len(data)) + data)


def _reply(source: str, correlation_id: str, result: str) -> bytes:
    return json.dumps({"schema_version": SCHEMA_VERSION, "msg_type": MSG_TYPE, "msg_id": str(uuid.uuid4()),
                       "timestamp_ms": int(time.time() * 1000), "source": source, "payload": {},
                       "correlation_id": correlation_id, "result": result}).encode("utf-8")


class TransportServer:
    """Listens for nodes and records their announcements in a LinkMonitor.

    It only listens on a loopback, private or link-local IPv4 address. `report` receives one line per event.
    """

    def __init__(self, config: TransportConfig, monitor: LinkMonitor | None = None,
                 report: Callable[[str], None] | None = None) -> None:
        config.require_enabled()
        host = check_media_address(config.host)
        self.config = config
        self.monitor = monitor or LinkMonitor()
        self.accepted = 0
        self.refused = 0
        self._report = report or (lambda line: None)
        self._context = server_context(config)
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(config.max_connections)
        self._stop = threading.Event()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._socket.bind((host, config.port))
            self._socket.listen()
        except OSError:
            self._socket.close()
            raise

    @property
    def address(self) -> tuple[str, int]:
        return self._socket.getsockname()

    def serve_forever(self) -> None:
        """Accepts connections until `close` is called, each one in its own thread."""
        self._socket.settimeout(0.2)
        while not self._stop.is_set():
            try:
                connection, _ = self._socket.accept()
            except TimeoutError:
                continue
            except OSError:
                if self._stop.is_set():
                    break
                raise
            if not self._slots.acquire(blocking=False):
                connection.close()
                self._refuse("too many connections")
                continue
            threading.Thread(target=self._handle, args=(connection,), daemon=True).start()

    def _refuse(self, reason: str) -> None:
        with self._lock:
            self.refused += 1
            self._report(f"refused: {reason}")

    def _handle(self, connection: socket.socket) -> None:
        try:
            with connection:
                connection.settimeout(self.config.timeout_s)
                with self._context.wrap_socket(connection, server_side=True) as secure:
                    self._converse(secure)
        except (OSError, ValueError) as error:  # ssl.SSLError is an OSError
            self._refuse(str(error))
        finally:
            self._slots.release()

    def _converse(self, secure: ssl.SSLSocket) -> None:
        names = certificate_names(secure.getpeercert())
        if self.config.allowed_peers and not set(names) & set(self.config.allowed_peers):
            raise ValueError("the certificate is not of an allowed node")
        while not self._stop.is_set():
            data = _read_frame(secure, self.config.timeout_s)
            if data is None:
                return
            node_id = parse_hello(data)
            message_id = json.loads(data)["msg_id"]
            trusted = node_id in names and (not self.config.allowed_peers or node_id in self.config.allowed_peers)
            if not trusted:
                _send_frame(secure, _reply(self.config.node_id, message_id, "nack"))
                raise ValueError(f"the certificate does not allow to announce {node_id}")
            with self._lock:
                self.monitor.on_hello(node_id, time.monotonic())
                self.accepted += 1
                self._report(f"accepted: {node_id}")
            _send_frame(secure, _reply(self.config.node_id, message_id, "ack"))

    def close(self) -> None:
        self._stop.set()
        self._socket.close()


class TransportClient:
    """One connection of a node to a listener. Use it in a `with` block."""

    def __init__(self, config: TransportConfig) -> None:
        config.require_enabled()
        self.config = config
        context = client_context(config)
        try:
            connection = socket.create_connection((config.host, config.port), timeout=config.timeout_s)
            try:
                self._secure = context.wrap_socket(connection, server_hostname=config.server_name or config.host)
            except (OSError, ValueError):
                connection.close()
                raise
        except (OSError, ValueError) as error:
            raise TransportError(f"connection refused: {error}") from None

    def heartbeat(self) -> float:
        """Announces this node and waits for the confirmation; returns the round trip in milliseconds."""
        message = build_hello(self.config.node_id, int(time.time() * 1000))
        started = time.monotonic()
        try:
            self._secure.settimeout(self.config.timeout_s)
            _send_frame(self._secure, message)
            data = _read_frame(self._secure, self.config.timeout_s)
            if data is None:
                raise TransportError("the listener closed the connection without confirming")
            reply = json.loads(data)
        except (OSError, ValueError, RecursionError) as error:
            raise TransportError(f"connection refused: {error}") from None
        if not isinstance(reply, dict) or reply.get("correlation_id") != json.loads(message)["msg_id"]:
            raise TransportError("the answer does not belong to the announcement")
        if reply.get("result") != "ack":
            raise TransportError("the listener refused the announcement")
        return (time.monotonic() - started) * 1000

    def close(self) -> None:
        self._secure.close()

    def __enter__(self) -> TransportClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def _say(line: str) -> None:
    print(line, flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexuswave_network.transport",
                                     description="Announcements over TLS with a certificate on both sides.")
    parser.add_argument("action", choices=("serve", "send"))
    parser.add_argument("--config", required=True)
    args = parser.parse_args(argv)
    try:
        config = load_transport_config(args.config)
        if args.action == "send":
            with TransportClient(config) as client:
                _say(f"confirmed in {client.heartbeat():.0f} ms")
            return 0
        server = TransportServer(config, report=_say)
    except (OSError, ValueError, TypeError, TransportError) as error:
        _say(f"refused: {error}")
        return 1
    host, port = server.address
    _say(f"listening on {host} {port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
