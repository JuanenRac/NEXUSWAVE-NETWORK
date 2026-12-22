"""NEXUSWAVE-NETWORK - tests of the discovery and link-state model.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network.link import DEGRADED, LOST, UNKNOWN, UP, LinkConfig, LinkMonitor, load_config


class LinkTest(unittest.TestCase):
    def setUp(self):
        self.monitor = LinkMonitor(LinkConfig())

    def test_unknown_until_announced(self):
        self.assertEqual(self.monitor.state("a", 0), UNKNOWN)
        self.assertTrue(self.monitor.on_hello("a", 0))
        self.assertFalse(self.monitor.on_hello("a", 1))

    def test_state_follows_silence(self):
        self.monitor.on_hello("a", 0, rtt_ms=20)
        self.assertEqual(self.monitor.state("a", 1.9), UP)
        self.assertEqual(self.monitor.state("a", 2.0), DEGRADED)
        self.assertEqual(self.monitor.state("a", 5.9), DEGRADED)
        self.assertEqual(self.monitor.state("a", 6.0), LOST)

    def test_slow_round_trip_degrades(self):
        self.monitor.on_hello("a", 0, rtt_ms=250)
        self.assertEqual(self.monitor.state("a", 0), UP)
        self.monitor.on_hello("a", 0, rtt_ms=250.5)
        self.assertEqual(self.monitor.state("a", 0), DEGRADED)

    def test_recovery_after_loss(self):
        self.monitor.on_hello("a", 0)
        self.assertEqual(self.monitor.state("a", 10), LOST)
        self.assertFalse(self.monitor.on_hello("a", 10))
        self.assertEqual(self.monitor.state("a", 10), UP)

    def test_expire_is_sorted_and_final(self):
        for node_id in ("c", "a", "b"):
            self.monitor.on_hello(node_id, 0)
        self.monitor.on_hello("b", 200)
        self.assertEqual(self.monitor.expire(301), ["a", "c"])
        self.assertEqual(self.monitor.snapshot(301), {"b": LOST})
        self.assertEqual(self.monitor.state("a", 301), UNKNOWN)

    def test_empty_id_refused(self):
        with self.assertRaises(ValueError):
            self.monitor.on_hello("", 0)

    def test_config_validation(self):
        for bad in ({"hello_interval_s": 0}, {"lost_after_missed": 1}, {"degraded_missed": 0},
                    {"forget_after_s": 5}, {"degraded_rtt_ms": -1}):
            with self.assertRaises(ValueError, msg=str(bad)):
                LinkConfig(**bad)

    def test_example_configuration_loads(self):
        config = load_config(ROOT / "docs" / "link.config.example.json")
        self.assertEqual(config, LinkConfig())

    def test_configuration_changes_behaviour(self):
        path = Path(tempfile.mkdtemp()) / "link.json"
        path.write_text(json.dumps({"hello_interval_s": 1, "lost_after_missed": 2}), encoding="utf-8")
        monitor = LinkMonitor(load_config(path))
        monitor.on_hello("a", 0)
        self.assertEqual(monitor.state("a", 2), LOST)

    def test_unknown_setting_refused(self):
        path = Path(tempfile.mkdtemp()) / "link.json"
        path.write_text(json.dumps({"hello_interval": 1}), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_config(path)


if __name__ == "__main__":
    unittest.main()
