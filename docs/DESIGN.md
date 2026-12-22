# Design

The agent applies the endpoint policy. `link.py` models the records of discovered components and the state of their link (unknown, up, degraded, lost) from announcements and a clock that the caller passes in; it sends nothing, and its thresholds come from a configuration file (`link.config.example.json`). Audio transport between nodes and synchronisation are not decided.
