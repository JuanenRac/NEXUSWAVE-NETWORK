"""NEXUSWAVE-NETWORK - discovery and link-state model.

A pure model: time and announcements are passed in by the caller, nothing is
sent and nothing is opened. Every threshold comes from a configuration file.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

UNKNOWN = "unknown"
UP = "up"
DEGRADED = "degraded"
LOST = "lost"

# Worst first: a chain is only as good as its worst link, and a node with no evidence is worse than a slow one.
_SEVERITY = (LOST, UNKNOWN, DEGRADED, UP)

_FIELDS = ("hello_interval_s", "lost_after_missed", "degraded_rtt_ms", "degraded_missed", "forget_after_s")


@dataclass(frozen=True)
class LinkConfig:
    hello_interval_s: float = 2.0
    lost_after_missed: int = 3
    degraded_rtt_ms: float = 250.0
    degraded_missed: int = 1
    forget_after_s: float = 300.0

    def __post_init__(self) -> None:
        # A NaN fails every comparison, so it would pass the checks below and no link would ever be declared lost.
        for name in _FIELDS:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number: {value!r}")
        for name in ("lost_after_missed", "degraded_missed"):
            if not isinstance(getattr(self, name), int):
                raise ValueError(f"{name} must be a whole number")
        if self.hello_interval_s <= 0 or self.forget_after_s <= 0 or self.degraded_rtt_ms <= 0:
            raise ValueError("intervals and thresholds must be positive")
        if self.degraded_missed < 1 or self.lost_after_missed <= self.degraded_missed:
            raise ValueError("lost_after_missed must be greater than degraded_missed, which must be at least 1")
        if self.forget_after_s <= self.lost_after_missed * self.hello_interval_s:
            raise ValueError("forget_after_s must be longer than the time needed to declare a link lost")


def load_config(path: str | Path) -> LinkConfig:
    """Reads the link settings; unknown keys are refused so a typo is not silent."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("the configuration must be a JSON object")
    unknown = sorted(set(data) - set(_FIELDS))
    if unknown:
        raise ValueError("unknown setting: " + ", ".join(unknown))
    return LinkConfig(**data)


@dataclass
class _Peer:
    last_seen: float
    rtt_ms: float | None


class LinkMonitor:
    """Tracks which nodes announced themselves and how healthy each link is."""

    def __init__(self, config: LinkConfig | None = None) -> None:
        self.config = config or LinkConfig()
        self._peers: dict[str, _Peer] = {}

    def on_hello(self, node_id: str, now: float, rtt_ms: float | None = None) -> bool:
        """Records an announcement. Returns True when the node is newly discovered."""
        if not node_id:
            raise ValueError("a node id is required")
        known = node_id in self._peers
        self._peers[node_id] = _Peer(now, rtt_ms)
        return not known

    def missed(self, node_id: str, now: float) -> int:
        peer = self._peers.get(node_id)
        if peer is None:
            return 0
        return max(0, int((now - peer.last_seen) // self.config.hello_interval_s))

    def state(self, node_id: str, now: float) -> str:
        peer = self._peers.get(node_id)
        if peer is None:
            return UNKNOWN
        missed = self.missed(node_id, now)
        if missed >= self.config.lost_after_missed:
            return LOST
        slow = peer.rtt_ms is not None and peer.rtt_ms > self.config.degraded_rtt_ms
        if missed >= self.config.degraded_missed or slow:
            return DEGRADED
        return UP

    def chain_state(self, node_ids: list[str], now: float) -> str:
        """The worst link state of the nodes of one leg of a chain, as the `link` of a leg observation."""
        if not node_ids:
            raise ValueError("a leg has at least one node")
        return min((self.state(node_id, now) for node_id in node_ids), key=_SEVERITY.index)

    def expire(self, now: float) -> list[str]:
        """Forgets nodes silent for longer than forget_after_s; returns their ids sorted."""
        gone = sorted(n for n, p in self._peers.items() if now - p.last_seen > self.config.forget_after_s)
        for node_id in gone:
            del self._peers[node_id]
        return gone

    def snapshot(self, now: float) -> dict[str, str]:
        return {node_id: self.state(node_id, now) for node_id in sorted(self._peers)}
