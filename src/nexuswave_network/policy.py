"""NEXUSWAVE-NETWORK - which endpoints are accepted.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit

ENCRYPTED = {"https", "wss", "mqtts"}
PLAIN = {"http", "ws", "mqtt"}

# Where unauthenticated audio may go or come from: loopback, private and link-local IPv4.
MEDIA_NETWORKS = tuple(
    ipaddress.ip_network(text) for text in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")
)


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
    # An IPv4 address written as IPv6 is judged by the IPv4 one: older Python releases count every one of them as private.
    if address.version == 6 and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    # 0.0.0.0, ::, broadcast, multicast and the reserved ranges are not one machine of this network, although the address
    # library counts some of them as private.
    if address.is_unspecified or address.is_multicast or (address.version == 4 and address.is_reserved):
        return False
    return address.is_private or address.is_loopback


def check_media_address(host: str) -> str:
    """Returns the address when audio may be sent to it: an IPv4 number that is loopback, private or link-local."""
    if not isinstance(host, str):
        raise ValueError("an address must be text")
    try:
        address = ipaddress.IPv4Address(host)
    except ValueError:
        raise ValueError(f"not an IPv4 address: {host!r}") from None
    if not any(address in network for network in MEDIA_NETWORKS):
        raise ValueError(f"audio is only sent to loopback, private and link-local addresses: {host}")
    return host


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
