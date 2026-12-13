"""WEB-001: the demo site builds, matches the engine and loads nothing external."""

import json
import re
from pathlib import Path

import pytest

from audit_studio import cli
from web.build import build
from web.scenarios import SCENARIOS

SOURCE = Path(__file__).resolve().parent.parent / "web" / "src"
IDS = [scenario["id"] for scenario in SCENARIOS]


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    return build(tmp_path_factory.mktemp("dist"))


def read(path):
    return path.read_text(encoding="utf-8")


def report_for(site, scenario_id):
    return json.loads(read(site / "data" / f"{scenario_id}.json"))


def test_build_writes_every_file(site):
    for name in ["index.html", "method.html", "styles.css", "_headers", "js/app.js", "data/index.json"]:
        assert (site / name).is_file(), name
    index = json.loads(read(site / "data" / "index.json"))
    assert [entry["id"] for entry in index] == IDS
    assert 3 <= len(IDS) <= 4
    for entry in index:
        assert (site / entry["json"]).is_file() and (site / entry["html"]).is_file()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=IDS)
def test_data_matches_the_command_line_engine(site, tmp_path, monkeypatch, scenario):
    monkeypatch.chdir(tmp_path)
    Path("input.json").write_text(json.dumps(scenario["build"]()), encoding="utf-8")
    cli.main(["analyze", "input.json", "--run-name", "web"])
    results = tmp_path / "audit-results" / "web"
    assert report_for(site, scenario["id"]) == json.loads(read(results / "report.json"))
    assert read(site / "reports" / f"{scenario['id']}.html") == read(results / "report.html")


def test_scenarios_show_what_their_descriptions_say(site):
    outcomes = {
        scenario_id: (
            report_for(site, scenario_id)["coverage"]["scan_status"],
            report_for(site, scenario_id)["summary"]["potential_issues"],
        )
        for scenario_id in IDS
    }
    assert outcomes == {
        "online-shop": ("complete", 1),
        "tidy-site": ("complete", 0),
        "consent-banner": ("complete", 0),
        "partial-scan": ("partial", 0),
    }
    assert report_for(site, "consent-banner")["consent"]["gcs"] == ["G100"]
    states = {row["state"] for row in report_for(site, "partial-scan")["inventory"]}
    assert "Could not check" in states and "Not observed" not in states


def test_building_twice_gives_identical_files(site, tmp_path):
    again = build(tmp_path)
    first = {p.relative_to(site): p.read_bytes() for p in site.rglob("*") if p.is_file()}
    second = {p.relative_to(again): p.read_bytes() for p in again.rglob("*") if p.is_file()}
    assert first == second


def test_pages_load_only_their_own_files(site):
    for page in site.rglob("*.html"):
        links = re.findall(r'\b(?:src|href|action|poster|srcset)\s*=\s*"([^"]*)"', read(page))
        for link in links:
            assert not re.match(r"(?i)[a-z]+:|//", link), f"{page.name}: {link}"
            if not link.startswith("#"):
                assert (page.parent / link.split("#")[0]).is_file(), f"{page.name}: missing {link}"
    assert not re.search(r"url\(|@import", read(site / "styles.css"))
    for script in (site / "js").glob("*.js"):
        assert not re.search(r"https?:|['\"`]//", read(script)), script.name


def test_no_markup_injection_functions():
    for script in SOURCE.rglob("*.js"):
        found = re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(", read(script))
        assert not found, f"{script.name}: {found.group()}"


def test_security_header_is_strict(site):
    headers = read(site / "_headers")
    policy = re.search(r"Content-Security-Policy: (.+)", headers).group(1)
    for rule in ["default-src 'none'", "script-src 'self';", "connect-src 'self'", "frame-ancestors 'none'"]:
        assert rule in policy
    assert "unsafe" not in policy and "*" not in policy
    assert "'sha256-" in policy and "__STYLE_HASHES__" not in headers
    for page in [site / "index.html", site / "method.html", site / "behind.html"]:
        assert not re.search(r"<style|\sstyle=|\son[a-z]+=|<script(?![^>]*\bsrc=)", read(page))


def test_pages_say_synthetic_and_carry_the_footer(site):
    for name in ["index.html", "method.html", "behind.html"]:
        page = read(site / name)
        assert "synthetic" in page.lower()
        assert "Designed by Zara Palevani | Built with Zara's Dev Crew" in page
    method = read(site / "method.html")
    assert "TikTok send path" in method and "<!-- assumed-patterns -->" not in method


def luminance(colour):
    channels = [int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first, second):
    low, high = sorted([luminance(first), luminance(second)])
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("theme", [0, 1], ids=["light", "dark"])
def test_text_colours_have_readable_contrast(theme):
    pattern = r"--([a-z-]+): light-dark\((#[0-9a-f]{6}), (#[0-9a-f]{6})\);"
    found = re.findall(pattern, read(SOURCE / "styles.css"))
    colours = {name: values[theme] for name, *values in found}
    pairs = [(text, back) for text in ["text", "muted", "accent"] for back in ["page", "surface"]]
    pairs += [("on-accent", "accent"), ("text", "notice")]
    for text, back in pairs:
        assert contrast(colours[text], colours[back]) >= 4.5, f"{text} on {back}"
