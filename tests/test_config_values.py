"""NEXUSWAVE-NETWORK - values of the link configuration and addresses that must be refused.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network.link import LinkConfig, load_config
from nexuswave_network.policy import parse_endpoint


class ConfigValuesTest(unittest.TestCase):
    def test_numbers_that_are_not_usable_are_refused(self):
        for name in ("hello_interval_s", "lost_after_missed", "degraded_rtt_ms", "degraded_missed", "forget_after_s"):
            for value in (float("nan"), float("inf"), True, "3", None):
                with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                    LinkConfig(**{name: value})

    def test_counts_are_whole_numbers(self):
        for name in ("lost_after_missed", "degraded_missed"):
            with self.subTest(name), self.assertRaises(ValueError):
                LinkConfig(**{name: 2.5})

    def test_a_file_that_is_not_an_object_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "link.json"
            for text in ("[]", "1", '"x"', "null", '{"hello_interval_s": NaN}'):
                path.write_text(text, encoding="utf-8")
                with self.subTest(text), self.assertRaises(ValueError):
                    load_config(path)


class UnspecifiedAddressTest(unittest.TestCase):
    def test_unspecified_addresses_are_not_private_destinations(self):
        for url in ("http://0.0.0.0:18190", "mqtt://[::]:1883"):
            with self.subTest(url), self.assertRaises(ValueError):
                parse_endpoint(url)


if __name__ == "__main__":
    unittest.main()
