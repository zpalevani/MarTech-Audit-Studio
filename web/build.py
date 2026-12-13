"""Build the static demo site into web/dist/ by running the real audit engine.

Run from the project root: .venv/Scripts/python.exe web/build.py
"""

import base64
import hashlib
import html
import json
import re
import shutil
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parent
sys.path.insert(0, str(WEB.parent))  # so this file can be run directly

from audit_studio import platforms  # noqa: E402
from audit_studio.findings import build_results  # noqa: E402
from audit_studio.observation import check_observation  # noqa: E402
from audit_studio.report_html import render  # noqa: E402
from audit_studio.report_json import build_report  # noqa: E402
from audit_studio.sanitize import sanitize  # noqa: E402
from web.advisory import build_advisory  # noqa: E402
from web.scenarios import SCENARIOS  # noqa: E402
from web.team import read_team  # noqa: E402

SOURCE = WEB / "src"
DIST = WEB / "dist"


def run_engine(observation):
    check_observation(observation)
    # Same path as the command line: the rules read the saved form of the evidence.
    evidence = json.loads(json.dumps(sanitize(observation)))
    return build_report(evidence, build_results(evidence))


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def style_hash(report_html):
    """Lets the security header allow the report's own style block and nothing else."""
    style = re.search(r"<style>(.*?)</style>", report_html, flags=re.DOTALL).group(1)
    digest = hashlib.sha256(style.encode("utf-8")).digest()
    return "'sha256-" + base64.b64encode(digest).decode("ascii") + "'"


def list_items(lines):
    return "\n".join(f"        <li>{html.escape(line)}</li>" for line in lines)


def team_rows(team):
    return "\n".join(
        f'        <tr class="{"used" if agent["used"] else "unused"}">'
        f'<th scope="row">{html.escape(agent["name"])}</th>'
        f"<td>{html.escape(agent['model'])}</td>"
        f"<td>{'Has done work' if agent['used'] else 'Available, not used'}</td></tr>"
        for agent in team
    )


def fill(path, placeholders):
    text = path.read_text(encoding="utf-8")
    for name, value in placeholders.items():
        text = text.replace(f"<!-- {name} -->", value)
    write(path, text)


def build(output=DIST):
    for folder in ("data", "reports", "js"):
        shutil.rmtree(output / folder, ignore_errors=True)

    index = []
    style_hashes = set()
    for scenario in SCENARIOS:
        report = run_engine(scenario["build"]())
        report_html = render(report).replace("\r\n", "\n")
        style_hashes.add(style_hash(report_html))
        entry = {
            "id": scenario["id"],
            "name": scenario["name"],
            "description": scenario["description"],
            "json": f"data/{scenario['id']}.json",
            "advisory": f"data/{scenario['id']}-advisory.json",
            "html": f"reports/{scenario['id']}.html",
        }
        write(output / entry["json"], json.dumps(report, indent=2))
        write(output / entry["advisory"], json.dumps(build_advisory(report), indent=2))
        write(output / entry["html"], report_html)
        index.append(entry)
    write(output / "data" / "index.json", json.dumps(index, indent=2))

    for source in SOURCE.rglob("*"):
        if source.is_file():
            write(output / source.relative_to(SOURCE), source.read_text(encoding="utf-8"))

    # Filled from the engine so these pages cannot drift from what it really does.
    fill(output / "method.html", {"assumed-patterns": list_items(platforms.assumed_limitations())})
    team = read_team()
    fill(output / "behind.html", {"agent-count": str(len(team)), "agent-rows": team_rows(team)})
    headers = (output / "_headers").read_text(encoding="utf-8")
    write(output / "_headers", headers.replace("__STYLE_HASHES__", " ".join(sorted(style_hashes))))
    return output


if __name__ == "__main__":
    print(f"Built {len(SCENARIOS)} scenarios into {build()}")
