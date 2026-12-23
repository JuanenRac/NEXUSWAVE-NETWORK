"""NEXUSWAVE-NETWORK - the sender side of the audio that goes to a node over two paths with parity packets.

A pure model: it builds the datagrams and says on which path each one goes. Nothing is opened and nothing is sent. The
receiver and the format of the parity packets are those of NEXUSWAVE-NODE-IP-MPX (docs/ROBUSTNESS.md there); the format is
of this project, not RFC 5109 nor SMPTE 2022-1.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass, fields
from pathlib import Path

from nexuswave_network.policy import check_media_address

MAX_PAYLOAD_BYTES = 8192
MAX_GROUP_SPAN = 511  # the largest window of the receiver is 512 packets


@dataclass(frozen=True)
class MediaPath:
    host: str
    port: int

    def __post_init__(self) -> None:
        check_media_address(self.host)
        if type(self.port) is not int or not 1024 <= self.port <= 65535:
            raise ValueError(f"port must be a whole number from 1024 to 65535: {self.port!r}")


@dataclass(frozen=True)
class MediaConfig:
    paths: tuple[MediaPath, ...]
    payload_type: int = 96
    fec_payload_type: int = 97
    row_length: int = 0  # consecutive packets per parity packet; 0: no row parity
    columns: int = 0  # step of the column parity; 0: no column parity
    column_depth: int = 0  # packets per column

    def __post_init__(self) -> None:
        if not 1 <= len(self.paths) <= 2:
            raise ValueError("one or two paths are needed")
        if len(set(self.paths)) != len(self.paths):
            raise ValueError("the two paths must differ in address or port")
        for name in ("payload_type", "fec_payload_type", "row_length", "columns", "column_depth"):
            if type(getattr(self, name)) is not int:
                raise ValueError(f"{name} must be a whole number")
        if not (96 <= self.payload_type <= 127 and 96 <= self.fec_payload_type <= 127):
            raise ValueError("payload types go from 96 to 127")
        if self.payload_type == self.fec_payload_type:
            raise ValueError("the parity packets need a payload type of their own")
        if self.row_length != 0 and not 2 <= self.row_length <= 255:
            raise ValueError("row_length is 0 or from 2 to 255")
        if self.columns == 0 and self.column_depth == 0:
            return
        if not (2 <= self.columns <= 255 and 2 <= self.column_depth <= 255):
            raise ValueError("columns and column_depth are both 0 or both from 2 to 255")
        if self.columns * (self.column_depth - 1) > MAX_GROUP_SPAN:
            raise ValueError("the column group is wider than the window of the receiver")


def load_media_config(path: str | Path) -> MediaConfig:
    """Reads a JSON object; unknown keys are refused so a typo is not silent."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the configuration must be a JSON object")
    unknown = sorted(set(data) - {field.name for field in fields(MediaConfig)})
    if unknown:
        raise ValueError("unknown setting: " + ", ".join(unknown))
    entries = data.get("paths")
    if not isinstance(entries, list) or not all(isinstance(e, dict) and set(e) == {"host", "port"} for e in entries):
        raise ValueError("paths is a list of objects with host and port")
    return MediaConfig(**{**data, "paths": tuple(MediaPath(**entry) for entry in entries)})


def rtp_header(payload_type: int, sequence: int, timestamp: int, ssrc: int) -> bytes:
    return struct.pack(">BBHII", 0x80, payload_type, sequence & 0xFFFF, timestamp & 0xFFFFFFFF, ssrc)


class ParityGroup:
    """XOR of the packets of one group."""

    def __init__(self) -> None:
        self.count = 0
        self._base = 0
        self._length = 0
        self._timestamp = 0
        self._payload = bytearray()

    def add(self, sequence: int, timestamp: int, payload: bytes) -> None:
        if self.count == 0:
            self._base = sequence & 0xFFFF
        self.count += 1
        self._length ^= len(payload)
        self._timestamp ^= timestamp & 0xFFFFFFFF
        self._payload.extend(bytes(max(0, len(payload) - len(self._payload))))
        for index, byte in enumerate(payload):
            self._payload[index] ^= byte

    def body(self, step: int) -> bytes:
        header = struct.pack(">HBBHHI", self._base, step, self.count, self._length, 0, self._timestamp)
        return header + bytes(self._payload)


class MediaSender:
    """Numbers the packets of a stream and gives the datagrams to send for each block of audio."""

    def __init__(self, config: MediaConfig, ssrc: int, first_sequence: int = 0) -> None:
        if not 0 <= ssrc <= 0xFFFFFFFF:
            raise ValueError("the source identifier is 32 bits")
        self.config = config
        self.ssrc = ssrc
        self._sequence = first_sequence & 0xFFFF
        self._parity_sequence = 0
        self._sent = 0
        self._row = ParityGroup()
        self._columns = [ParityGroup() for _ in range(config.columns)]

    def packet(self, payload: bytes, timestamp: int) -> list[tuple[int, bytes]]:
        """Returns (path index, datagram) pairs: the audio packet on every path, then the parity packets now complete."""
        if not 0 < len(payload) <= MAX_PAYLOAD_BYTES:
            raise ValueError(f"a payload holds 1 to {MAX_PAYLOAD_BYTES} bytes")
        config = self.config
        sequence = self._sequence
        datagrams = [rtp_header(config.payload_type, sequence, timestamp, self.ssrc) + payload]
        if config.row_length:
            self._row.add(sequence, timestamp, payload)
            if self._row.count == config.row_length:
                datagrams.append(self._parity(self._row, 1))
                self._row = ParityGroup()
        if config.columns:
            index = self._sent % config.columns
            column = self._columns[index]
            column.add(sequence, timestamp, payload)
            if column.count == config.column_depth:
                datagrams.append(self._parity(column, config.columns))
                self._columns[index] = ParityGroup()
        self._sequence = (sequence + 1) & 0xFFFF
        self._sent += 1
        return [(path, datagram) for datagram in datagrams for path in range(len(config.paths))]

    def _parity(self, group: ParityGroup, step: int) -> bytes:
        header = rtp_header(self.config.fec_payload_type, self._parity_sequence, 0, self.ssrc)
        self._parity_sequence = (self._parity_sequence + 1) & 0xFFFF
        return header + group.body(step)
