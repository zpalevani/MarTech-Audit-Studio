"""Audit limits and the kill switch.

They keep a runaway script or a mistake from hammering websites. Settings and counts
live in audit-app-data/, which Git ignores. If a file cannot be read, audits stop
rather than run without limits.
"""

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

DATA_FOLDER = Path(__file__).resolve().parent.parent / "audit-app-data"
DEFAULTS = {"daily_limit": 5, "monthly_limit": 100}


class LimitReached(Exception):
    """The message is safe to show."""


def load_config(folder=DATA_FOLDER):
    config = dict(DEFAULTS)
    path = folder / "config.json"
    if path.exists():
        given = json.loads(path.read_text(encoding="utf-8-sig"))
        unknown = set(given) - set(DEFAULTS)
        if unknown:
            raise ValueError(f"Unknown settings in config.json: {', '.join(sorted(unknown))}")
        config.update(given)
    for name, value in config.items():
        if not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} in config.json must be a whole number, 0 or more.")
    return config


class Quota:
    def __init__(self, config, folder=DATA_FOLDER):
        self.config = config
        self.folder = folder
        self.lock = threading.Lock()

    def stopped(self):
        return (self.folder / "STOP").exists()

    def set_stopped(self, stopped):
        self.folder.mkdir(exist_ok=True)
        if stopped:
            (self.folder / "STOP").write_text("Audits are switched off.\n", encoding="utf-8")
        else:
            (self.folder / "STOP").unlink(missing_ok=True)

    def usage(self):
        now = datetime.now(timezone.utc)
        today, month = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
        path = self.folder / "usage.json"
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if saved.get("month") != month:
            saved = {"month": month, "month_total": 0}
        if saved.get("day") != today:
            saved.update(day=today, day_total=0)
        return saved

    def take(self):
        """Count one audit, or raise LimitReached. Counted before it runs, so failures count too."""
        with self.lock:
            try:
                if self.stopped():
                    raise LimitReached("Analyses are switched off.")
                usage = self.usage()
                if usage["day_total"] >= self.config["daily_limit"]:
                    raise LimitReached("Today's analysis limit is reached. It resets at 00:00 UTC.")
                if usage["month_total"] >= self.config["monthly_limit"]:
                    raise LimitReached("This month's analysis limit is reached.")
                usage["day_total"] += 1
                usage["month_total"] += 1
                self.folder.mkdir(exist_ok=True)
                temporary = self.folder / "usage.json.new"
                temporary.write_text(json.dumps(usage, indent=2), encoding="utf-8")
                os.replace(temporary, self.folder / "usage.json")
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                raise LimitReached("The usage record could not be read, so analyses are paused.") from None
