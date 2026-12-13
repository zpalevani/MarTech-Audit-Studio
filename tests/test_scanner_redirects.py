"""Security review fixes: main-page redirects, and no raw data on disk.

Browser navigation is mocked, so no file, share or data address is ever opened.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

from live_scanner.address_guard import Refused
from live_scanner.browser import _PageLoad
from live_scanner.fetcher import fetch
from live_scanner.fixture_network import FixtureNetwork, find_openssl
from live_scanner.limits import Budget
from live_scanner.recorder import Recorder

PROJECT = Path(__file__).resolve().parent.parent
CONFIRMED = {"shop.example", "www.shop.example"}
BAD_DESTINATIONS = [
    "file:///c:/windows/win.ini",
    "file://server/share/page.html",
    "\\\\server\\share\\page.html",
    "data:text/html,hello",
    "javascript:alert(1)",
    "https://other.example/",
    "//other.example/path",
    "https://bat.bing.com/bat.js",  # a listed vendor file is never a page
]
SITES = {
    "shop.example": {
        f"/bad{number}": (302, {"Location": destination}, b"")
        for number, destination in enumerate(BAD_DESTINATIONS)
    },
    "bat.bing.com": {"/bat.js": (200, {}, b"x")},
}
SITES["shop.example"]["/good"] = (302, {"Location": "https://www.shop.example/"}, b"")


@pytest.fixture(scope="module")
def network():
    if not find_openssl():
        pytest.skip("openssl not found")
    with FixtureNetwork(SITES) as fixtures:
        yield fixtures


def navigation_fetch(network, url):
    return fetch("GET", url, CONFIRMED, network, Budget(), follow_redirects=False)


@pytest.mark.parametrize("number", range(len(BAD_DESTINATIONS)))
def test_bad_redirect_is_refused_before_the_browser_hears_of_it(network, number):
    with pytest.raises(Refused):
        navigation_fetch(network, f"https://shop.example/bad{number}")


def test_redirect_to_a_confirmed_host_is_handed_back(network):
    response = navigation_fetch(network, "https://shop.example/good")
    assert response.redirect_to == "https://www.shop.example/"


def test_a_page_may_not_be_a_vendor_file(network):
    with pytest.raises(Refused):
        navigation_fetch(network, "https://bat.bing.com/bat.js")


def mocked_load(network):
    load = _PageLoad("https://shop.example/", CONFIRMED, network, Budget(), Recorder())
    load.page = mock.Mock()
    return load


@pytest.mark.parametrize("destination", BAD_DESTINATIONS)
def test_goto_is_never_called_with_a_bad_destination(destination):
    load = mocked_load(None)
    load.navigate(destination)
    load.page.goto.assert_not_called()
    assert load.result.failures == {"blocked_redirect"}


@pytest.mark.parametrize("destination", BAD_DESTINATIONS)
def test_every_later_destination_is_checked_before_goto(destination):
    load = mocked_load(None)
    load.page.goto.side_effect = lambda *a, **k: setattr(load, "next_url", destination)
    load.navigate("https://shop.example/")
    assert [call.args[0] for call in load.page.goto.call_args_list] == ["https://shop.example/"]
    assert load.result.failures == {"blocked_redirect"}


# A run that is killed while the raw observation is being cleaned.
KILLED_RUN = """
import os
from audit_studio.demo import build_observation
from live_scanner import report

observation = build_observation()
observation["run"]["requested_url"] += "?planted=RAWSECRET99"
observation["requests"][0]["url"] += "&planted=RAWSECRET99"
report.sanitize = lambda data: os._exit(9)
report.analyze_in_memory(observation, "killed")
"""


def files_containing(folder, text):
    return [path for path in folder.rglob("*")
            if path.is_file() and path.name != "child.py" and text in path.read_bytes()]


def test_a_killed_run_leaves_no_raw_data_on_disk(tmp_path):
    (tmp_path / "child.py").write_text(KILLED_RUN, encoding="utf-8")
    environment = {**os.environ, "TEMP": str(tmp_path), "TMP": str(tmp_path),
                   "PYTHONPATH": str(PROJECT), "PYTHONDONTWRITEBYTECODE": "1"}
    run = subprocess.run([sys.executable, str(tmp_path / "child.py")], cwd=tmp_path,
                         env=environment, timeout=60)
    assert run.returncode == 9
    assert files_containing(tmp_path, b"RAWSECRET99") == []


def test_report_is_made_without_a_raw_file(tmp_path, monkeypatch):
    from audit_studio.demo import build_observation
    from live_scanner import report

    monkeypatch.chdir(tmp_path)
    assert report.analyze_in_memory(build_observation(), "memory") == 0
    folder = tmp_path / "audit-results" / "memory"
    assert json.loads((folder / "report.json").read_text(encoding="utf-8"))["synthetic"] is True
    assert files_containing(tmp_path, b"demo-visitor") == []
