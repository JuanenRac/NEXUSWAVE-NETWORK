# Tests

```bash
python -m unittest discover -s tests
```

| File | What it checks |
|---|---|
| `test_policy.py`, `test_policy_limits.py` | accepted and refused addresses, edges of the private ranges, command line |
| `test_link.py` | link states, expiry, configuration values that are refused |
| `test_discovery.py` | announcements on the loopback, refused datagrams |
| `test_transport.py` | TLS with certificates on both sides between two processes; expired, foreign, missing and wrong certificates are refused. It needs the `openssl` program, which creates the certificates in a temporary folder |
| `test_docs.py` | this documentation names every setting with its default and every document it links exists |

The tests are deterministic and use only the loopback of the computer. Nothing has been tried on a network with more than one machine.
