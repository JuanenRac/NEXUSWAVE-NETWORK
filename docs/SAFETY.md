# Safety

The agent never sends commands to equipment. Plain protocols are refused outside private addresses, and broadcast, multicast and reserved addresses are never taken as private.

Audio is only addressed to loopback, private and link-local IPv4 numbers. It carries no authentication or encryption: use a network that is trusted.
