# Messages

Messages follow the NEXUSWAVE-CORE envelope. The announcement of the simulated discovery is a `state.heartbeat` message with an empty payload; `source` is the node identifier. A datagram over 1024 bytes, or with a missing, extra or wrong field, is refused and counted. Over the loopback it is not authenticated, so it must not be used to decide anything on a real network.

The encrypted transport sends the same announcement preceded by its length (4 bytes, big endian). The answer is an envelope of the same type with `correlation_id` set to the `msg_id` of the announcement and `result` `ack` or `nack`. `source` must be a DNS name of the certificate of the sender.
