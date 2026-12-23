"""NEXUSWAVE-NETWORK - which endpoints are accepted.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit

ENCRYPTED = {"https", "wss", "mqtts"}
PLAIN = {"http", "ws", "mqtt"}


@dataclass(frozen=True)
class Endpoint:
    scheme: str
    host: str
    port: int | None


def _is_local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    # 0.0.0.0 and :: are not a destination, although the address library counts them as private.
    return not address.is_unspecified and (address.is_private or address.is_loopback)


def parse_endpoint(url: str) -> Endpoint:
    """Returns the endpoint or raises ValueError with the reason."""
    parts = urlsplit(url)
    scheme, host = parts.scheme.lower(), parts.hostname
    if scheme not in ENCRYPTED | PLAIN or not host:
        raise ValueError("unsupported address")
    if parts.username or parts.password:
        raise ValueError("credentials must not be part of the address")
    if scheme in PLAIN and not _is_local(host):
        raise ValueError("an unencrypted protocol is only accepted on a private address")
    return Endpoint(scheme, host, parts.port)
