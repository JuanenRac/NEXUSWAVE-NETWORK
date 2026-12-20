"""NEXUSWAVE-NETWORK - tests of the endpoint policy.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network.cli import main
from nexuswave_network.policy import parse_endpoint


class PolicyTest(unittest.TestCase):
    def test_accepted(self):
        for url in ("http://192.168.1.10:18090", "mqtt://localhost:1883", "mqtts://broker.example", "https://8.8.8.8"):
            parse_endpoint(url)

    def test_refused(self):
        for url in ("http://8.8.8.8", "mqtt://broker.example", "ftp://localhost", "http://a:b@localhost", "nonsense"):
            with self.assertRaises(ValueError, msg=url):
                parse_endpoint(url)

    def test_example_configuration_is_accepted(self):
        for url in json.loads((ROOT / "docs" / "config.example.json").read_text(encoding="utf-8")).values():
            self.assertEqual(main([url]), 0)


if __name__ == "__main__":
    unittest.main()
