"""NEXUSWAVE-NETWORK - tests of limits and failures of the endpoint policy.

Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>. GPL-3.0-or-later.
"""
import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nexuswave_network.cli import main
from nexuswave_network.policy import Endpoint, parse_endpoint


class PrivateRangeTest(unittest.TestCase):
    def test_edges_of_the_private_ranges(self):
        for host in ("10.0.0.1", "10.255.255.255", "172.16.0.1", "172.31.255.255", "192.168.0.1", "127.0.0.1", "[::1]", "[fd00::1]"):
            self.assertEqual(parse_endpoint(f"http://{host}").scheme, "http", host)

    def test_just_outside_the_private_ranges(self):
        for host in ("11.0.0.1", "172.15.255.255", "172.32.0.1", "192.169.0.1", "[2001:4860:4860::8888]"):
            with self.assertRaises(ValueError, msg=host):
                parse_endpoint(f"http://{host}")

    def test_names_that_only_look_local(self):
        for host in ("localhost.example.com", "127.0.0.1.example.com", "notlocalhost", "192.168.1.1.nip.example"):
            with self.assertRaises(ValueError, msg=host):
                parse_endpoint(f"ws://{host}")

    def test_encrypted_schemes_accept_any_host(self):
        for url in ("https://example.org", "wss://[2001:db8::1]:443", "mqtts://203.0.113.9:8883"):
            parse_endpoint(url)


class ShapeTest(unittest.TestCase):
    def test_scheme_and_host_are_case_insensitive(self):
        endpoint = parse_endpoint("HTTP://LOCALHOST:80")
        self.assertEqual((endpoint.scheme, endpoint.host), ("http", "localhost"))
        self.assertEqual(parse_endpoint("HTTPS://Example.ORG").host, "example.org")

    def test_port_is_kept_and_optional(self):
        self.assertEqual(parse_endpoint("mqtt://localhost").port, None)
        self.assertEqual(parse_endpoint("mqtt://localhost:1883").port, 1883)
        self.assertEqual(parse_endpoint("mqtt://localhost:0").port, 0)
        self.assertEqual(parse_endpoint("mqtt://localhost:65535").port, 65535)

    def test_port_out_of_range_or_not_a_number_is_refused(self):
        for url in ("mqtt://localhost:65536", "mqtt://localhost:99999999", "mqtt://localhost:abc", "mqtt://localhost:-1"):
            with self.assertRaises(ValueError, msg=url):
                parse_endpoint(url)

    def test_the_endpoint_is_immutable_and_comparable(self):
        endpoint = parse_endpoint("https://example.org:8443/path?x=1")
        self.assertEqual(endpoint, Endpoint("https", "example.org", 8443))
        with self.assertRaises(AttributeError):
            endpoint.host = "other"  # type: ignore[misc]


class RefusalTest(unittest.TestCase):
    def test_empty_and_malformed_addresses(self):
        for url in ("", " ", "://", "http://", "https:///path", "localhost", "localhost:1883", "//localhost", "http:/localhost"):
            with self.assertRaises(ValueError, msg=repr(url)):
                parse_endpoint(url)

    def test_other_schemes_are_refused_even_on_localhost(self):
        for url in ("ftp://localhost", "file://localhost/etc", "javascript://localhost", "tcp://127.0.0.1:1883", "ssh://localhost"):
            with self.assertRaises(ValueError, msg=url):
                parse_endpoint(url)

    def test_credentials_are_refused_on_every_scheme(self):
        for url in ("https://user@example.org", "https://:pass@example.org", "mqtts://u:p@example.org", "http://u:p@127.0.0.1"):
            with self.assertRaises(ValueError, msg=url) as caught:
                parse_endpoint(url)
            self.assertIn("credentials", str(caught.exception))

    def test_the_reason_tells_the_two_refusals_apart(self):
        with self.assertRaises(ValueError) as unsupported:
            parse_endpoint("gopher://localhost")
        with self.assertRaises(ValueError) as plain:
            parse_endpoint("http://example.org")
        self.assertIn("unsupported", str(unsupported.exception))
        self.assertIn("unencrypted", str(plain.exception))


class CliTest(unittest.TestCase):
    def run_cli(self, url):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main([url])
        return code, output.getvalue().strip()

    def test_accepted_address(self):
        self.assertEqual(self.run_cli("mqtts://broker.example:8883"), (0, "accepted: mqtts broker.example"))

    def test_refused_address_gives_exit_code_one_and_the_reason(self):
        code, text = self.run_cli("http://8.8.8.8")
        self.assertEqual(code, 1)
        self.assertTrue(text.startswith("refused: "), text)

    def test_a_port_out_of_range_is_refused_not_a_crash(self):
        self.assertEqual(self.run_cli("http://localhost:70000")[0], 1)

    def test_a_missing_argument_is_a_usage_error(self):
        with self.assertRaises(SystemExit) as caught, redirect_stderr(io.StringIO()):
            main([])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
