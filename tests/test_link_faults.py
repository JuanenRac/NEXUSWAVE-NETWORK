"""NEXUSWAVE-NETWORK - faults injected between the announcements of the nodes and the link model.

The channel is simulated: announcements are built and read as on the wire, and are cut, dropped or delayed on the way.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT.parent / "NEXUSWAVE-CORE" / "src"
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network.discovery import build_hello, parse_hello
from nexuswave_network.link import DEGRADED, LOST, UNKNOWN, UP, LinkMonitor

LEGS = {"main": ["audio-a", "mpx-a"], "backup": ["audio-b", "mpx-b"]}


class Channel:
    """Announcements from every node to every observer, with faults."""

    def __init__(self, *observers):
        self.monitors = {name: LinkMonitor() for name in observers}
        self.cut = set()  # (node, observer) pairs that cannot reach each other
        self.keep_one_in = 1
        self.sent = 0
        self.now = 0.0

    def run(self, seconds):
        for _ in range(int(seconds / 2)):
            self.now += 2.0
            self.sent += 1
            for leg in LEGS.values():
                for node in leg:
                    datagram = build_hello(node, int(self.now * 1000))
                    for name, monitor in self.monitors.items():
                        if (node, name) not in self.cut and self.sent % self.keep_one_in == 0:
                            monitor.on_hello(parse_hello(datagram), self.now)

    def view(self, observer):
        return {leg: self.monitors[observer].chain_state(nodes, self.now) for leg, nodes in LEGS.items()}


class LinkFaultTest(unittest.TestCase):
    def test_a_lost_node_takes_its_leg_down_and_back(self):
        channel = Channel("left")
        channel.run(10)
        self.assertEqual(channel.view("left"), {"main": UP, "backup": UP})
        channel.cut.add(("mpx-a", "left"))
        channel.run(10)
        self.assertEqual(channel.view("left"), {"main": LOST, "backup": UP})
        channel.cut.clear()
        channel.run(2)
        self.assertEqual(channel.view("left")["main"], UP)

    def test_lost_announcements_degrade_before_the_link_is_lost(self):
        channel = Channel("left")
        channel.run(10)
        channel.keep_one_in = 100
        channel.run(2)
        self.assertEqual(channel.view("left")["main"], DEGRADED)
        channel.run(6)
        self.assertEqual(channel.view("left")["main"], LOST)

    def test_a_leg_never_heard_is_unknown(self):
        channel = Channel("left")
        channel.cut.add(("audio-b", "left"))
        channel.run(10)
        self.assertEqual(channel.view("left")["backup"], UNKNOWN)

    def test_a_partition_gives_two_observers_opposite_views(self):
        channel = Channel("left", "right")
        channel.run(10)
        channel.cut |= {(node, "left") for node in LEGS["backup"]} | {(node, "right") for node in LEGS["main"]}
        channel.run(10)
        self.assertEqual(channel.view("left"), {"main": UP, "backup": LOST})
        self.assertEqual(channel.view("right"), {"main": LOST, "backup": UP})

    def test_a_leg_needs_a_node(self):
        with self.assertRaises(ValueError):
            LinkMonitor().chain_state([], 0)


@unittest.skipUnless((CORE / "nexuswave_core" / "redundancy.py").is_file(), "NEXUSWAVE-CORE is not next to this repository")
class SwitchingOverTheLinksTest(unittest.TestCase):
    """The controllers of NEXUSWAVE-CORE fed by the simulated links."""

    def setUp(self):
        sys.path.insert(0, str(CORE))
        from nexuswave_core import redundancy
        self.core = redundancy
        self.channel = Channel("left", "right")
        self.controllers = {name: redundancy.RedundancyController("fm-chain", 0, controller_id=name)
                            for name in self.channel.monitors}

    def run_both(self, seconds, talk=True):
        for _ in range(int(seconds / 2)):
            self.channel.run(2)
            now = int(self.channel.now * 1000)
            for name, controller in self.controllers.items():
                for leg, link in self.channel.view(name).items():
                    controller.observe(leg, self.core.LegObservation(now, link=link), now)
            if talk:
                for name, controller in self.controllers.items():
                    for peer, other in self.controllers.items():
                        if peer != name:
                            controller.peer_report(peer, other.active, now, now)
            for controller in self.controllers.values():
                controller.evaluate(now)
        return {name: controller.active for name, controller in self.controllers.items()}

    def test_a_lost_link_moves_both_controllers(self):
        self.run_both(10)
        self.channel.cut |= {("mpx-a", "left"), ("mpx-a", "right")}
        self.assertEqual(self.run_both(30), {"left": "backup", "right": "backup"})

    def test_opposite_views_lock_instead_of_splitting_for_good(self):
        self.run_both(10)
        self.channel.cut |= {(node, "right") for node in LEGS["main"]}
        self.assertEqual(self.run_both(30), {"left": "main", "right": "backup"})
        for controller in self.controllers.values():
            self.assertEqual(controller.locks, ["split_brain"])


if __name__ == "__main__":
    unittest.main()
