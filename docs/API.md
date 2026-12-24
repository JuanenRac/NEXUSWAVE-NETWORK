# Programming interface

The package offers no HTTP interface. Time is given by the caller, in seconds.

## `nexuswave_network.policy`

* `parse_endpoint(url)` returns `Endpoint(scheme, host, port)` or raises `ValueError`. Accepted schemes: `https`, `wss`, `mqtts`; and `http`, `ws`, `mqtt` only for `localhost`, loopback and private addresses. Credentials in the address are refused. A host name other than `localhost` is never treated as private.

* `check_media_address(host)` returns the address or raises `ValueError`: only loopback, private and link-local IPv4 numbers, never a name, `0.0.0.0`, broadcast or multicast.

## `nexuswave_network.media`

The sender side of the audio that goes to NEXUSWAVE-NODE-IP-MPX. It builds datagrams and opens nothing.

* `MediaConfig`, `MediaPath`, `load_media_config(path)`: see [CONFIGURATION.md](CONFIGURATION.md).
* `MediaSender(config, ssrc, first_sequence=0).packet(payload, timestamp)` returns `(path index, datagram)` pairs: the RTP packet on every path, then the parity packets that are now complete.
* `ParityGroup` and `rtp_header`: the parity format, described in `docs/ROBUSTNESS.md` of NEXUSWAVE-NODE-IP-MPX. It is not RFC 5109 nor SMPTE 2022-1.

## `nexuswave_network.link`

* `LinkConfig`, `load_config(path)`: see [CONFIGURATION.md](CONFIGURATION.md).
* `LinkMonitor(config).on_hello(node_id, now, rtt_ms=None)` returns `True` for a new node.
* `state(node_id, now)` is `unknown`, `up`, `degraded` or `lost`; `missed(node_id, now)` counts the missed announcements.
* `chain_state(node_ids, now)` is the worst state among the nodes of one leg of a chain (`lost`, `unknown`, `degraded`, `up`). Its values are those of the `link` of a leg observation of `nexuswave_core.redundancy`.
* `expire(now)` forgets silent nodes and returns their identifiers; `snapshot(now)` returns the state of every node.

## `nexuswave_network.discovery`

* `build_hello(node_id, timestamp_ms)` and `parse_hello(datagram)`: the announcement described in [MESSAGES.md](MESSAGES.md).
* `Listener(monitor, host, port)` and `announce(node_id, address, timestamp_ms)`: loopback addresses only.

## `nexuswave_network.transport`

* `TransportConfig`, `load_transport_config(path)`: see [CONFIGURATION.md](CONFIGURATION.md).
* `TransportServer(config, monitor=None, report=None)`: `serve_forever()`, `close()`, `address`, `accepted`, `refused`.
* `TransportClient(config)`: in a `with` block; `heartbeat()` returns the round trip in milliseconds or raises `TransportError`.
* `server_context(config)` and `client_context(config)` return the `ssl.SSLContext` of each side.

## Command line

See [USAGE.md](USAGE.md). Exit code 0 when the address or every identifier is accepted, 1 when refused, 2 for wrong arguments.
