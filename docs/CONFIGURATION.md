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

## Other files

`config.example.json` shows the addresses a deployment would give to the policy. No program reads it yet.

The package reads no environment variable.
