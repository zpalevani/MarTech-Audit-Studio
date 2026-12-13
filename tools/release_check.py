"""Produce release evidence: tests, clean installation and a dependency check.

Run from the project folder:  .venv\\Scripts\\python.exe tools\\release_check.py
It needs the internet to download packages and to ask osv.dev about known
security flaws. Only public package names and versions are sent.
Results are written to docs/evidence/.
"""
import datetime
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
EVIDENCE = PROJECT / "docs" / "evidence"


def scrub(text, extra=()):
    """Keep personal folder paths out of saved evidence."""
    for folder, label in [*extra, (PROJECT, "<project>"), (Path.home(), "<home>")]:
        for form in (str(folder), folder.as_posix(), str(folder).replace("\\", "\\\\")):
            text = text.replace(form, label)
    return text


def run(command, folder):
    result = subprocess.run(command, cwd=folder, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", timeout=1200)
    return result.returncode, result.stdout + result.stderr


def pinned_packages():
    lines = (PROJECT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    return [line.strip().split("==") for line in lines if "==" in line]


def known_flaws(name, version):
    query = {"package": {"name": name, "ecosystem": "PyPI"}, "version": version}
    request = urllib.request.Request(
        "https://api.osv.dev/v1/query", data=json.dumps(query).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "release-check"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return [item["id"] for item in json.load(response).get("vulns", [])]


def dependency_report():
    lines = ["Source: https://api.osv.dev (PyPI advisories)",
             "Covers the Python packages only, not the Chromium browser or openssl.", ""]
    for name, version in pinned_packages():
        try:
            found = known_flaws(name, version)
            lines.append(f"{name}=={version}: {', '.join(found) if found else 'no known flaws listed'}")
        except OSError as error:
            lines.append(f"{name}=={version}: NOT CHECKED ({type(error).__name__})")
    return "\n".join(lines) + "\n"


def copy_project(target):
    """Copy what a fresh clone would contain: tracked files and new files that are not ignored."""
    _, listing = run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], PROJECT)
    for relative in listing.splitlines():
        source = PROJECT / relative
        if source.is_file():
            destination = target / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)


def clean_install_report():
    """Install into an empty environment and run everything there."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        copy = Path(folder).resolve() / "project"
        copy.mkdir()
        copy_project(copy)
        python = str(copy / ".venv" / "Scripts" / "python.exe")
        steps = [
            ("create environment", [sys.executable, "-m", "venv", ".venv"]),
            ("install packages", [python, "-m", "pip", "install", "-r", "requirements.txt"]),
            ("install browser", [python, "-m", "playwright", "install", "chromium"]),
            ("installed versions", [python, "-m", "pip", "freeze"]),
            ("all tests", [python, "-m", "pytest", "-v"]),
            ("offline demo input", [python, "-m", "audit_studio.demo"]),
            ("scanner demo", [python, "-m", "live_scanner", "demo"]),
            ("website build", [python, "web/build.py"]),
        ]
        lines = [f"Python: {sys.version}"]
        passed = True
        for title, command in steps:
            code, output = run(command, copy)
            shown = " ".join(["python" if part in (python, sys.executable) else part
                              for part in command])
            lines += ["", f"=== {title}: {shown} (exit code {code})", output.rstrip()]
            if code != 0:
                passed = False
                break
        return passed, scrub("\n".join(lines) + "\n", extra=[(copy, "<clean copy>")])


def main():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    _, commit = run(["git", "rev-parse", "HEAD"], PROJECT)
    _, changes = run(["git", "status", "--porcelain"], PROJECT)
    header = (f"Date: {datetime.datetime.now().isoformat(timespec='seconds')}\n"
              f"Commit: {commit.strip()}\n"
              f"Uncommitted changes:\n{changes or 'none'}\n")

    passed, install_log = clean_install_report()
    (EVIDENCE / "clean-install-and-tests.txt").write_text(header + install_log, encoding="utf-8")
    dependencies = dependency_report()
    (EVIDENCE / "dependency-check.txt").write_text(header + dependencies, encoding="utf-8")

    print("Clean install and tests:", "passed" if passed else "FAILED")
    print(dependencies)


if __name__ == "__main__":
    main()
