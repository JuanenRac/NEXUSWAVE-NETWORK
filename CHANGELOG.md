# Changelog

## [Unreleased]

- Project manifest: maturity `functional`, shown by the README files and the banner. Tried with automated tests and simulation, not on real hardware.
- Shared project tool: `ctest` runs with `--no-tests=error`, so a test build that registers no test fails instead of passing.
- The changelog is no longer merged with `merge=union`, which left entries repeated or in the wrong section.

## [0.0.2] - Encrypted transport and stricter address checks

- An IPv4 address written as IPv6 (`::ffff:...`) is judged as the IPv4 address, so a public one is never accepted without encryption, whatever the Python release.
- Transport: an answer nested too deeply ends as a refused connection instead of an unexpected error.
- More tests: cut and oversized frames, a listener that closes or answers something else, the connection limit, unusable key files and the command line.
- CI: a push starts the workflows only on `main`, so a pull request is no longer checked twice.
- Encrypted transport (`transport.py`): announcements between two programs over TCP with TLS 1.2 or later and a certificate on both sides. Off unless the configuration enables it; it trusts only the authority of the installation, refuses expired, foreign, missing and wrongly named certificates, and a node can only announce a name its certificate carries. Commands `serve` and `send`, an example configuration and how to create the certificates (`docs/`). No certificate or key in the repository. Tests between two processes with certificates created by the test; not tried between two machines.
- The test that calls without a certificate states TLS 1.2 as the lowest version (code scanning alert).
- CodeQL workflow: newer pinned version of the CodeQL action.
- The project manifest and the texts of the README files (eight languages) describe what the repository does today in place of calling it a skeleton.
- README (eight languages): the quick facts give the number of automated tests. The list of repositories includes NEXUSWAVE-IOS.

### Changed

- Project manifest: `evidence` is now `simulator`, from `tests/test_discovery.py` (simulated discovery on the loopback). The maturity does not change; nothing has run on hardware.

## [0.0.1] - Endpoint policy, discovery and link monitoring

- README in eight languages brought up to date with what is on `main`, generated from NEXUSWAVE-DOCS.

- `LinkMonitor.chain_state`: the link state of one leg of a main and backup chain, the worst among its nodes. Tests with injected faults (lost link, partition, lost and late announcements) over a simulated channel; the switching itself is tested with NEXUSWAVE-CORE when it is next to the repository.
- Model of the sender of the audio that goes to a node (`media.py`): one or two paths with the same stream, and parity packets over rows and columns in the format of NEXUSWAVE-NODE-IP-MPX. Its configuration refuses unknown or inconsistent settings and addresses that are not loopback, private or link-local. It opens and sends nothing. Host tests only.
- Fixed: the endpoint policy took broadcast (`255.255.255.255`) and reserved IPv4 addresses as private, so an unencrypted protocol was accepted on them.
- Fixed: the link configuration accepted `NaN` (no link was ever declared lost), infinity, booleans, text and fractional counts, and a file holding something other than a JSON object; all are refused with a `ValueError`.
- Fixed: the unspecified addresses `0.0.0.0` and `::` were accepted for unencrypted protocols.
- Documentation of installation, configuration, programming interface, security and tests (`docs/`), with a test that keeps it in step with the code.
- The simulated discovery binds and sends to the loopback address it has checked, not to the text it was given; more addresses refused in the tests (code scanning alert).
- Discovery simulated on the loopback (`discovery.py`): announcements as `state.heartbeat` messages over UDP, strict reading of what arrives, and a listener that records them in the link model. It refuses any address that is not loopback and sends nothing unless called; it is not authenticated. Host tests only.
- The default port of NEXUSWAVE-SERVER is now 18190 (it was 18090, which another program of the same machine uses); the defaults and examples here follow.
- Screenshots in the eight READMEs, taken from the running software (`docs/screenshots/`); the captions say where the data comes from. The `Screenshots` workflow of NEXUSWAVE-DOCS takes them again.

- README (eight languages) and `docs/DESIGN.md`: state the address rule and the discovery and link-state model that exist, which send nothing.
- Tests of limits and failures of the endpoint policy: edges of the private ranges, names that only look local, case, ports out of range, malformed and empty addresses, credentials on every scheme, the two refusal reasons and the exit codes of the command line. Deterministic, without network.
- Discovery and link-state model (`link.py`): announcements and the clock are passed in, so it is deterministic; nodes are reported as unknown, up, degraded or lost, and forgotten after a silence. It sends nothing and opens no connection. Its thresholds are read from a configuration file (`docs/link.config.example.json`) that refuses unknown settings and inconsistent values, with host tests.

- The project manifest states its level of evidence (`evidence`: `none`, nothing has been shown to work on a bench or in use) and whether the repository depends on hardware (`hardware_bound`: `false`).
- Repository skeleton: manifest, documentation in eight languages, shared checks and CI.
- Transport, discovery and secure communication: first minimal structure with its tests.

### Changed

- The banner has the same composition as in the sister ecosystem: the emblem on the left, the name, the group and the technologies.
- The name and e-mail of the author are now in the file headers and in an author section of the README in the eight languages.
- The shared validator requires `evidence` and `hardware_bound` in the project manifest.
- The workflows use the newer pinned versions of the actions they call.
