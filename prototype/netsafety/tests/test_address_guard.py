import inspect
import unittest
from pathlib import Path

import address_guard
from address_guard import FixtureInjection, Refused, check_target, is_public_address

PUBLIC_IP = "93.184.216.34"  # only checked as text; nothing connects to it


def fixed_resolver(*addresses):
    return FixtureInjection(resolver=lambda host, port: list(addresses),
                            allowed_loopback=frozenset())


class AddressTests(unittest.TestCase):
    def test_forbidden_addresses(self):
        forbidden = [
            "127.0.0.1", "127.9.9.9", "0.0.0.0", "10.0.0.1", "172.16.0.1", "192.168.1.1",
            "169.254.169.254", "100.64.0.1", "100.100.100.200", "168.63.129.16",
            "192.0.0.192", "224.0.0.1", "239.255.255.250", "240.0.0.1", "255.255.255.255",
            "::", "::1", "::127.0.0.1", "fe80::1", "fec0::1", "fc00::1", "fd00:ec2::254",
            "ff02::1", "::ffff:127.0.0.1", f"::ffff:{PUBLIC_IP}", "64:ff9b::7f00:1",
            "2002:7f00:1::", "2001::1", "2001:db8::1", "fe80::1%12", "not-an-address",
        ]
        for address in forbidden:
            with self.subTest(address=address):
                self.assertFalse(is_public_address(address))

    def test_public_addresses(self):
        for address in (PUBLIC_IP, "8.8.8.8", "2606:4700:4700::1111"):
            with self.subTest(address=address):
                self.assertTrue(is_public_address(address))


class UrlTests(unittest.TestCase):
    def test_bad_urls_are_refused(self):
        bad = [
            "ftp://example.test/", "file:///c:/x", "ws://example.test/", "data:text/html,x",
            "http:///nohost", "http://user:pw@example.test/", "http://@example.test/",
            "http://example.test\\@127.0.0.1/", "http://exa mple.test/", "http://example.test\t/",
            "http://example.test./", "http://%31%32%37.0.0.1/", "http://\uff11.test/",
            "http://2130706433/", "http://0x7f000001/", "http://0x7f.0.0.1/",
            "http://017700000001/", "http://0177.0.0.1/", "http://127.1/", "http://127.0.0.01/",
            "http://127.0.0.1./", "http://1.2.3.4.5/", "http://example.0x1/",
            "http://[fe80::1%25eth0]/", "http://[::1/", "http://example.test:99999/",
        ]
        injection = fixed_resolver(PUBLIC_IP)
        for url in bad:
            with self.subTest(url=url):
                with self.assertRaises(Refused):
                    check_target(url, injection)

    def test_literal_forbidden_targets(self):
        for url in ("http://127.0.0.1/", "http://[::1]/", "http://[::ffff:127.0.0.1]/",
                    "http://169.254.169.254/latest/"):
            with self.subTest(url=url):
                with self.assertRaises(Refused):
                    check_target(url)

    def test_public_name_and_default_ports(self):
        target = check_target("https://Example.TEST/a?b=1", fixed_resolver(PUBLIC_IP))
        self.assertEqual((target.ip, target.url.host, target.url.port),
                         (PUBLIC_IP, "example.test", 443))

    def test_other_ports_are_refused(self):
        for port in (0, 22, 8080, 8443):
            with self.subTest(port=port):
                with self.assertRaises(Refused):
                    check_target(f"http://example.test:{port}/", fixed_resolver(PUBLIC_IP))

    def test_one_forbidden_answer_refuses_the_name(self):
        for addresses in ((PUBLIC_IP, "10.0.0.1"), ("10.0.0.1", PUBLIC_IP), ()):
            with self.subTest(addresses=addresses):
                with self.assertRaises(Refused):
                    check_target("http://example.test/", fixed_resolver(*addresses))


class InjectionTests(unittest.TestCase):
    def setUp(self):
        self.injection = FixtureInjection(
            resolver=lambda host, port: ["127.0.0.1"],
            allowed_loopback=frozenset({("127.0.0.1", 5000), ("10.0.0.1", 5000)}),
        )

    def test_only_the_exact_pair_is_allowed(self):
        self.assertEqual(check_target("http://site.test:5000/", self.injection).ip, "127.0.0.1")
        for url in ("http://site.test:5001/", "http://127.0.0.2:5000/"):
            with self.subTest(url=url):
                with self.assertRaises(Refused):
                    check_target(url, self.injection)

    def test_injection_cannot_open_a_non_loopback_address(self):
        with self.assertRaises(Refused):
            check_target("http://10.0.0.1:5000/", self.injection)

    def test_without_injection_the_same_target_is_refused(self):
        with self.assertRaises(Refused):
            check_target("http://127.0.0.1:5000/")

    def test_no_user_input_can_create_the_injection(self):
        product_folder = Path(address_guard.__file__).parent
        for source_file in product_folder.glob("*.py"):
            source = source_file.read_text(encoding="utf-8")
            with self.subTest(file=source_file.name):
                for word in ("os.environ", "getenv", "sys.argv", "argparse", "FixtureInjection("):
                    self.assertNotIn(word, source)
        self.assertIsNone(inspect.signature(check_target).parameters["injection"].default)


if __name__ == "__main__":
    unittest.main()
