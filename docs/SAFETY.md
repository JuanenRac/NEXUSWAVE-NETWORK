# Safety

The agent never sends commands to equipment. Plain protocols are refused outside private addresses, and broadcast, multicast and reserved addresses are never taken as private.

The encrypted transport is off unless it is enabled. It trusts only the authority of the installation, requires a certificate on both sides and refuses an expired one. It does not check revocation lists: to remove a node, take it out of `allowed_peers` or renew the authority. It carries announcements only, no commands and no audio.

Audio is only addressed to loopback, private and link-local IPv4 numbers. It carries no authentication or encryption: use a network that is trusted.
