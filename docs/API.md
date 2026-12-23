# Programming interface

The package offers no HTTP interface. Time is given by the caller, in seconds.

## `nexuswave_network.policy`

* `parse_endpoint(url)` returns `Endpoint(scheme, host, port)` or raises `ValueError`. Accepted schemes: `https`, `wss`, `mqtts`; and `http`, `ws`, `mqtt` only for `localhost`, loopback and private addresses. Credentials in the address are refused. A host name other than `localhost` is never treated as private.

## `nexuswave_network.link`

* `LinkConfig`, `load_config(path)`: see [CONFIGURATION.md](CONFIGURATION.md).
* `LinkMonitor(config).on_hello(node_id, now, rtt_ms=None)` returns `True` for a new node.
* `state(node_id, now)` is `unknown`, `up`, `degraded` or `lost`; `missed(node_id, now)` counts the missed announcements.
* `expire(now)` forgets silent nodes and returns their identifiers; `snapshot(now)` returns the state of every node.

## `nexuswave_network.discovery`

* `build_hello(node_id, timestamp_ms)` and `parse_hello(datagram)`: the announcement described in [MESSAGES.md](MESSAGES.md).
* `Listener(monitor, host, port)` and `announce(node_id, address, timestamp_ms)`: loopback addresses only.

## Command line

See [USAGE.md](USAGE.md). Exit code 0 when the address or every identifier is accepted, 1 when refused, 2 for wrong arguments.
