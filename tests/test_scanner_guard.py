"""Scanner: external and private targets are refused, and no input can change that."""

from pathlib import Path

import pytest

from live_scanner import cli
from live_scanner.address_guard import Refused, check_target, is_public_address, parse_url
from live_scanner.allow_list import is_allowed
from live_scanner.scanner import ScanRefused, scan

PACKAGE = Path(__file__).resolve().parent.parent / "live_scanner"
PUBLIC_IP = "93.184.216.34"  # only compared as text; nothing connects to it


class Network:
    """A stand-in that answers lookups with whatever a test asks for."""

    fixture_servers = frozenset({("127.0.0.1", 50000)})
    sites = {"shop.example": {}}

    def __init__(self, *answers):
        self.answers = list(answers)

    def lookup(self, host, port):
        return self.answers


def refusal_code(url, network):
    with pytest.raises(Refused) as caught:
        check_target(url, network)
    return caught.value.code


@pytest.mark.parametrize("address", [
    "127.0.0.1", "0.0.0.0", "10.0.0.1", "172.16.0.1", "192.168.1.1", "169.254.169.254",
    "100.64.0.1", "168.63.129.16", "224.0.0.1", "240.0.0.1", "255.255.255.255", "::", "::1",
    "fe80::1", "fc00::1", "fd00:ec2::254", "ff02::1", "::ffff:127.0.0.1", "64:ff9b::7f00:1",
    "2002:7f00:1::", "2001::1",
])
def test_private_and_special_addresses_are_refused(address):
    assert not is_public_address(address)
    assert refusal_code("https://shop.example/", Network((address, 443))) == "forbidden_address"


@pytest.mark.parametrize("address", [PUBLIC_IP, "8.8.8.8", "2606:4700:4700::1111"])
def test_even_public_addresses_are_refused(address):
    network = Network((address, 443))
    assert refusal_code("https://shop.example/", network) == "external_scanning_disabled"


@pytest.mark.parametrize("url", [
    f"http://{PUBLIC_IP}/", "http://127.0.0.1/", "http://[::1]/", "http://169.254.169.254/x",
    "http://2130706433/", "http://0x7f.0.0.1/", "http://127.1/", "http://user:pw@shop.example/",
    "file:///c:/windows/win.ini", "http://shop.example./", "http://exa mple.example/",
    "http://" + "a" * 64 + ".example/", "http://" + "a." * 130 + "example/",
    "http://127.0.0.1:50000/", "http://shop.example:8080/",
])
def test_bad_addresses_are_refused(url):
    refusal_code(url, Network(("127.0.0.1", 50000)))


def test_one_forbidden_answer_poisons_the_name():
    network = Network(("127.0.0.1", 50000), ("10.0.0.1", 443))
    assert refusal_code("https://shop.example/", network) == "forbidden_address"


def test_only_the_exact_fixture_server_is_reachable():
    assert check_target("https://shop.example/", Network(("127.0.0.1", 50000))).port == 50000
    assert refusal_code("https://shop.example/", Network(("127.0.0.1", 50001))) == "forbidden_address"


def test_allow_list_checks_method_host_and_scheme():
    def allowed(method, url):
        return is_allowed(method, parse_url(url), {"shop.example"})

    assert allowed("GET", "http://shop.example/a") and allowed("HEAD", "https://shop.example/a")
    assert allowed("GET", "https://bat.bing.com/bat.js")
    assert not allowed("GET", "http://bat.bing.com/bat.js")  # listed entries need https
    assert not allowed("POST", "https://shop.example/a")
    assert not allowed("GET", "https://sub.shop.example/")
    assert not allowed("GET", "https://bat.bing.com/action/0")


def test_scan_refuses_external_and_unconfirmed_targets_without_any_request(monkeypatch):
    monkeypatch.setattr("live_scanner.scanner.DenyProxy", None)  # it must not get that far
    for url, confirmed in (
        ("https://example.com/", ["example.com"]),
        ("http://10.0.0.1/", ["10.0.0.1"]),
        ("https://shop.example/", []),
        ("https://shop.example/", ["other.example"]),
        ("ftp://shop.example/", ["shop.example"]),
    ):
        with pytest.raises(ScanRefused):
            scan(url, confirmed, Network())


@pytest.mark.parametrize("arguments", [
    ["demo", "https://example.com/"],
    ["demo", "--url", "https://example.com/"],
    ["demo", "--confirm-host", "example.com"],
    ["scan", "https://example.com/"],
    [],
])
def test_command_line_takes_no_address(arguments, capsys):
    assert cli.main(arguments) == 2


def test_environment_cannot_enable_another_target(monkeypatch):
    for name in ("ALLOW_EXTERNAL", "LIVE_SCANNER_URL", "HTTPS_PROXY", "HTTP_PROXY"):
        monkeypatch.setenv(name, "https://example.com/")
    network = Network((PUBLIC_IP, 443))
    assert refusal_code("https://shop.example/", network) == "external_scanning_disabled"


def test_only_one_module_looks_up_names_and_none_reads_the_environment():
    for path in PACKAGE.glob("*.py"):
        source = path.read_text(encoding="utf-8")
        for word in ("getaddrinfo", "gethostbyname", "os.environ", "getenv", "sys.argv"):
            # public_network.py is the one place that may look up a real name.
            if (path.name, word) != ("public_network.py", "getaddrinfo"):
                assert word not in source, f"{path.name}: {word}"


def test_refusals_carry_only_a_code_never_the_address():
    with pytest.raises(Refused) as caught:
        check_target("https://shop.example/?secret=abc def", Network())
    assert str(caught.value) == "invalid_url"
