# Configuration

## Link model

`nexuswave_network.link.load_config(path)` reads a JSON object; `link.config.example.json` holds the defaults. A setting that is left out keeps its default. An unknown name, a value that is not a finite number or an inconsistent set of values is refused with a `ValueError`.

| Setting | Default | Meaning |
|---|---|---|
| `hello_interval_s` | 2.0 | seconds between two announcements of a node; positive |
| `lost_after_missed` | 3 | whole number of missed announcements after which the link is lost; greater than `degraded_missed` |
| `degraded_missed` | 1 | whole number of missed announcements after which the link is degraded; 1 or more |
| `degraded_rtt_ms` | 250.0 | a round trip longer than this marks the link degraded; positive |
| `forget_after_s` | 300.0 | a node silent for longer is forgotten by `expire`; longer than `lost_after_missed` times `hello_interval_s` |

## Media paths

`nexuswave_network.media.load_media_config(path)` reads a JSON object; `media.config.example.json` shows one with two paths and row parity. No program sends audio with it: it configures the model of the sender.

| Setting | Default | Meaning |
|---|---|---|
| `paths` | required | one or two objects with `host` (loopback, private or link-local IPv4) and `port` (1024 to 65535), different from each other |
| `payload_type` | 96 | RTP payload type of the audio, 96 to 127 |
| `fec_payload_type` | 97 | payload type of the parity packets, different from the audio |
| `row_length` | 0 | consecutive packets per parity packet, 2 to 255; 0: none |
| `columns` | 0 | step of the column parity, 2 to 255; 0: none |
| `column_depth` | 0 | packets per column, 2 to 255; `columns` times (`column_depth` - 1) is at most 511 |

## Encrypted transport

`nexuswave_network.transport.load_transport_config(path)` reads a JSON object; `transport.config.example.json` shows the one of a node, switched off. An unknown name is refused. A relative file path starts at the folder of the configuration file.

| Setting | Default | Meaning |
|---|---|---|
| `enabled` | false | nothing listens and nothing connects unless it is `true` |
| `node_id` | "" | identifier of this side, the same as the DNS name of its certificate |
| `host` | "127.0.0.1" | server: the loopback, private or link-local IPv4 address it listens on. Node: the address it connects to |
| `port` | 18192 | TCP port; 0 lets the system choose one for the server |
| `server_name` | "" | node: name the certificate of the server must have; empty: `host` |
| `ca_file` | "" | certificate of the authority of the installation; no other is trusted |
| `cert_file` | "" | certificate of this side |
| `key_file` | "" | private key of this side, without password |
| `allowed_peers` | [] | server: identifiers that are accepted; empty: any certificate of the authority |
| `timeout_s` | 10.0 | seconds allowed for the connection and for each message |
| `max_connections` | 16 | server: connections served at the same time |

## Other files

`config.example.json` shows the addresses a deployment would give to the policy. No program reads it yet.

The package reads no environment variable.
