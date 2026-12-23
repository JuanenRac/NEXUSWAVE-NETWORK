"""NEXUSWAVE-NETWORK - discovery announcements, simulated on the loopback of one computer.

An announcement is a `state.heartbeat` message with the envelope of the NEXUSWAVE contracts. The socket only binds and
sends to loopback addresses, so nothing leaves the computer; nothing is sent unless this module is run or called.

    python -m nexuswave_network.discovery node-a node-b     announces the nodes to a listener and prints its view

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import socket
import time
import uuid

from nexuswave_network.link import LinkMonitor

SCHEMA_VERSION = "0.0.1"
MSG_TYPE = "state.heartbeat"
MAX_DATAGRAM = 1024
NODE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


def build_hello(node_id: str, timestamp_ms: int) -> bytes:
    if NODE_ID.fullmatch(node_id) is None or timestamp_ms < 0:
        raise ValueError("invalid node id or time")
    return json.dumps({"schema_version": SCHEMA_VERSION, "msg_type": MSG_TYPE, "msg_id": str(uuid.uuid4()),
                       "timestamp_ms": timestamp_ms, "source": node_id, "payload": {}}).encode("utf-8")


def parse_hello(datagram: bytes) -> str:
    """Returns the node that announced itself; raises ValueError for anything that is not an announcement."""
    if len(datagram) > MAX_DATAGRAM:
        raise ValueError("datagram too long")
    try:
        message = json.loads(datagram.decode("utf-8"))
    except RecursionError:
        raise ValueError("datagram nested too deeply") from None
    required = {"schema_version", "msg_type", "msg_id", "timestamp_ms", "source", "payload"}
    if not isinstance(message, dict) or set(message) != required:
        raise ValueError("not an announcement")
    source, stamp = message["source"], message["timestamp_ms"]
    if (message["schema_version"] != SCHEMA_VERSION or message["msg_type"] != MSG_TYPE
            or not isinstance(message["msg_id"], str) or not isinstance(message["payload"], dict)
            or type(stamp) is not int or stamp < 0
            or not isinstance(source, str) or NODE_ID.fullmatch(source) is None):
        raise ValueError("not an announcement")
    return source


def _loopback(host: str) -> str:
    """The loopback address that was checked, to use instead of what was given; ValueError for any other."""
    address = ipaddress.IPv4Address(host)
    if not address.is_loopback:
        raise ValueError("the simulated discovery only uses loopback addresses")
    return str(address)


class Listener:
    """Receives announcements on the loopback and records them in a LinkMonitor."""

    def __init__(self, monitor: LinkMonitor, host: str = "127.0.0.1", port: int = 0) -> None:
        host = _loopback(host)
        self.monitor = monitor
        self.refused = 0
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self._socket.bind((host, port))
        except OSError:
            self._socket.close()
            raise

    @property
    def address(self) -> tuple[str, int]:
        return self._socket.getsockname()

    def receive(self, now: float, timeout_s: float = 0.0) -> str | None:
        """Takes one datagram: the node it announces, or None when there is none or it is refused."""
        self._socket.settimeout(timeout_s)
        try:
            datagram, _ = self._socket.recvfrom(MAX_DATAGRAM + 1)
            node_id = parse_hello(datagram)
        except (BlockingIOError, TimeoutError):
            return None
        except (OSError, ValueError):  # Windows reports a datagram that does not fit as an error
            self.refused += 1
            return None
        self.monitor.on_hello(node_id, now)
        return node_id

    def close(self) -> None:
        self._socket.close()


def announce(node_id: str, address: tuple[str, int], timestamp_ms: int) -> None:
    """Sends one announcement to a listener on the loopback."""
    address = (_loopback(address[0]), address[1])
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
        sender.sendto(build_hello(node_id, timestamp_ms), address)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexuswave_network.discovery",
                                     description="Simulated discovery on the loopback of this computer.")
    parser.add_argument("node_ids", nargs="+")
    args = parser.parse_args(argv)
    listener = Listener(LinkMonitor())
    try:
        for node_id in args.node_ids:
            try:
                announce(node_id, listener.address, int(time.time() * 1000))
            except ValueError as error:
                print(f"refused: {node_id!r}: {error}")
                return 1
            listener.receive(time.monotonic(), timeout_s=1.0)
        for node_id, state in listener.monitor.snapshot(time.monotonic()).items():
            print(f"{node_id}: {state}")
    finally:
        listener.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
