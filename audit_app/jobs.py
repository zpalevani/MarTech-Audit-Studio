"""Run the worker with a minimal environment and a hard time limit."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from live_scanner.profiles import remove_leftovers

PROJECT = Path(__file__).resolve().parent.parent
HARD_LIMIT_SECONDS = 150
# Only what Windows, Python and Playwright need. Keys, proxy settings, debug switches and
# certificate overrides in the parent's environment never reach the browser.
KEPT_VARIABLES = (
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA",
    "APPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "COMSPEC", "PATH",
    "HOME", "PLAYWRIGHT_BROWSERS_PATH",
)


class AuditFailed(Exception):
    """The message is safe to show to the person who asked for the audit."""


def worker_environment():
    kept = {name: value for name, value in os.environ.items() if name.upper() in KEPT_VARIABLES}
    return {**kept, "PYTHONPATH": str(PROJECT), "PYTHONDONTWRITEBYTECODE": "1"}


def stop_process_tree(process):
    """The browser and its helper processes must not outlive the worker."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)


def run_audit(url, seconds=HARD_LIMIT_SECONDS):
    process = subprocess.Popen(
        [sys.executable, "-m", "audit_app.worker"], cwd=PROJECT, env=worker_environment(),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        start_new_session=os.name != "nt",
    )
    try:
        output, _ = process.communicate(json.dumps({"url": url}).encode("utf-8"), timeout=seconds)
    except subprocess.TimeoutExpired:
        stop_process_tree(process)
        process.communicate()
        remove_leftovers()
        raise AuditFailed("The analysis took too long and was stopped.") from None
    try:
        answer = json.loads(output)
    except ValueError:
        raise AuditFailed("The analysis stopped unexpectedly.") from None
    if not answer.pop("ok", False):
        raise AuditFailed(answer.get("message", "The analysis failed."))
    return answer
