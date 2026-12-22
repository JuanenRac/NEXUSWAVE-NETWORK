# Messages

Messages follow the NEXUSWAVE-CORE envelope. The announcement of the simulated discovery is a `state.heartbeat` message with an empty payload; `source` is the node identifier. A datagram over 1024 bytes, or with a missing, extra or wrong field, is refused and counted. It is not authenticated, so it must not be used to decide anything on a real network.
