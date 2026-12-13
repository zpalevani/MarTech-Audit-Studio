"""Run the whole test suite and save the raw output with the details needed to repeat it."""

import hashlib
import platform
import subprocess
import sys
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

from playwright.sync_api import sync_playwright

PROTOTYPE_FOLDER = Path(__file__).resolve().parent
PROJECT_ROOT = PROTOTYPE_FOLDER.parent.parent
RESULTS_FILE = PROTOTYPE_FOLDER / "test-results.txt"
TEST_ARGUMENTS = ["-m", "unittest", "discover", "-v",
                  "-s", "prototype/netsafety", "-t", "prototype/netsafety"]
SUMMARY_WORDS = ("FAIL", "ERROR", "skipped", "Ran ", "OK", "Error:")


def chromium_version():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            headless=True, channel="chromium", chromium_sandbox=True,
            args=["--host-resolver-rules=MAP * ~NOTFOUND", "--disable-background-networking"],
        )
        found = browser.version
        browser.close()
    return found


def fingerprints():
    """Short hashes, so a reader can tell whether the code changed after this run."""
    return [
        f"  {hashlib.sha256(path.read_bytes()).hexdigest()[:16]}  "
        f"{path.relative_to(PROTOTYPE_FOLDER).as_posix()}"
        for path in sorted(PROTOTYPE_FOLDER.rglob("*.py"))
    ]


def main():
    started = datetime.now().astimezone()
    # -u keeps printed details next to the test that printed them.
    run = subprocess.run(
        [sys.executable, "-u", *TEST_ARGUMENTS], cwd=PROJECT_ROOT, text=True,
        errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    header = [
        f"Command: .venv/Scripts/python.exe -u {' '.join(TEST_ARGUMENTS)} (from the project root)",
        f"Date: {started.isoformat(timespec='seconds')}",
        f"Python: {platform.python_version()}",
        f"Playwright: {version('playwright')}",
        f"Chromium: {chromium_version()}",
        f"Windows: {platform.version()}",
        f"Exit code: {run.returncode}",
        "Code fingerprints (SHA-256, first 16 characters):",
        *fingerprints(),
    ]
    RESULTS_FILE.write_text("\n".join(header) + "\n\n" + run.stdout, encoding="utf-8")

    print("\n".join(header[:7]))
    for line in run.stdout.splitlines():
        if any(word in line for word in SUMMARY_WORDS):
            print(line)


if __name__ == "__main__":
    main()
