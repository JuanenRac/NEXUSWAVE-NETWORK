"""NEXUSWAVE-NETWORK - the sender side of the audio paths: refusals, numbering and the parity format.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import json
import random
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network.media import MediaConfig, MediaPath, MediaSender, ParityGroup, load_media_config, rtp_header
from nexuswave_network.policy import check_media_address, parse_endpoint

ONE = (MediaPath("127.0.0.1", 5004),)
TWO = (MediaPath("192.168.1.10", 5004), MediaPath("10.0.0.10", 5004))


def xor(parts):
    out = bytearray(max(len(part) for part in parts))
    for part in parts:
        for index, byte in enumerate(part):
            out[index] ^= byte
    return bytes(out)


class AddressTest(unittest.TestCase):
    def test_only_addresses_of_this_network_take_audio(self):
        for good in ("127.0.0.1", "10.1.2.3", "172.16.0.1", "172.31.255.254", "192.168.0.5", "169.254.3.4"):
            self.assertEqual(check_media_address(good), good)
        for bad in ("0.0.0.0", "255.255.255.255", "224.0.0.1", "239.1.1.1", "8.8.8.8", "172.32.0.1", "100.64.0.1",
                    "192.0.2.1", "240.0.0.1", "localhost", "::1", "", "1.2.3", None, 3232235777):
            with self.subTest(bad), self.assertRaises(ValueError):
                check_media_address(bad)

    def test_the_endpoint_policy_refuses_broadcast_and_reserved(self):
        for host in ("255.255.255.255", "240.0.0.1", "224.0.0.1"):
            with self.subTest(host), self.assertRaises(ValueError):
                parse_endpoint(f"http://{host}/")


class ConfigTest(unittest.TestCase):
    def test_bad_settings_are_refused(self):
        for bad in (
            {"paths": ()},
            {"paths": ONE * 3},
            {"paths": ONE * 2},
            {"paths": ONE, "payload_type": 95},
            {"paths": ONE, "fec_payload_type": 96},
            {"paths": ONE, "row_length": 1},
            {"paths": ONE, "row_length": True},
            {"paths": ONE, "columns": 5},
            {"paths": ONE, "column_depth": 5},
            {"paths": ONE, "columns": 1, "column_depth": 5},
            {"paths": ONE, "columns": 255, "column_depth": 4},
        ):
            with self.subTest(bad), self.assertRaises(ValueError):
                MediaConfig(**bad)
        for port in (0, 80, 70000, "5004", True):
            with self.subTest(port), self.assertRaises(ValueError):
                MediaPath("127.0.0.1", port)

    def test_the_file_is_read_strictly(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "media.json"
            path.write_text((ROOT / "docs" / "media.config.example.json").read_text(encoding="utf-8"), encoding="utf-8")
            config = load_media_config(path)
            self.assertEqual((len(config.paths), config.row_length), (2, 5))
            for bad in ([], {"paths": [], "typo": 1}, {"paths": "127.0.0.1"}, {"paths": [{"host": "127.0.0.1"}]},
                        {"paths": [{"host": "8.8.8.8", "port": 5004}]}, {}):
                path.write_text(json.dumps(bad), encoding="utf-8")
                with self.subTest(bad), self.assertRaises(ValueError):
                    load_media_config(path)


class SenderTest(unittest.TestCase):
    def test_the_parity_format_is_the_one_of_the_node(self):
        # The same bytes are checked by the receiver of NEXUSWAVE-NODE-IP-MPX.
        group = ParityGroup()
        group.add(100, 1000, bytes([1, 2, 3, 4]))
        group.add(101, 1240, bytes([0x10, 0x20]))
        packet = rtp_header(97, 7, 0, 0x11223344) + group.body(1)
        self.assertEqual(packet.hex(), "806100070000000011223344" "006401020006000000000730" "11220304")

    def test_every_path_takes_the_same_datagrams(self):
        sender = MediaSender(MediaConfig(TWO), ssrc=5, first_sequence=65535)
        first = sender.packet(b"ab", 0)
        self.assertEqual([path for path, _ in first], [0, 1])
        self.assertEqual(first[0][1], first[1][1])
        self.assertEqual(struct.unpack(">H", first[0][1][2:4]), (65535,))
        self.assertEqual(struct.unpack(">H", sender.packet(b"ab", 240)[0][1][2:4]), (0,))
        with self.assertRaises(ValueError):
            sender.packet(b"", 0)
        with self.assertRaises(ValueError):
            sender.packet(bytes(8193), 0)

    def test_rows_and_columns_rebuild_what_they_protect(self):
        rng = random.Random(1)
        payloads = [rng.randbytes(rng.choice((6, 12, 18))) for _ in range(60)]
        sender = MediaSender(MediaConfig(ONE, row_length=4, columns=3, column_depth=5), ssrc=9, first_sequence=65520)
        sent = [datagram for n, payload in enumerate(payloads) for _, datagram in sender.packet(payload, n * 240)]
        parity = [d for d in sent if d[1] == 97]
        self.assertEqual(len(parity), 60 // 4 + (60 // 15) * 3)
        self.assertEqual([struct.unpack(">H", d[2:4])[0] for d in parity], list(range(len(parity))))
        for datagram in parity:
            base, step, count, length, zero, timestamp = struct.unpack(">HBBHHI", datagram[12:24])
            members = [(base + i * step - 65520) & 0xFFFF for i in range(count)]
            self.assertEqual(zero, 0)
            self.assertEqual(datagram[24:], xor([payloads[n] for n in members]))
            for n in members:
                length ^= len(payloads[n])
                timestamp ^= n * 240
            self.assertEqual((length, timestamp), (0, 0))


if __name__ == "__main__":
    unittest.main()
