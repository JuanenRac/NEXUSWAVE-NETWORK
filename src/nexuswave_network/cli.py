"""NEXUSWAVE-NETWORK - command line of the network agent.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""

from __future__ import annotations

import argparse

from nexuswave_network.policy import parse_endpoint


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nexuswave-network", description="Check an address against the policy.")
    parser.add_argument("url")
    args = parser.parse_args(argv)
    try:
        endpoint = parse_endpoint(args.url)
    except ValueError as error:
        print(f"refused: {error}")
        return 1
    print(f"accepted: {endpoint.scheme} {endpoint.host}")
    return 0
