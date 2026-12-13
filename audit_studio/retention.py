"""Save results under audit-results/ and delete the tool's own results after 30 days."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

RESULTS_FOLDER = "audit-results"
MARKER_NAME = ".audit-studio-files.json"
OUTPUT_NAMES = ("evidence.json", "report.json", "report.html")
MAX_AGE = timedelta(days=30)


class UnsafeLocation(Exception):
    pass


def results_root():
    return Path.cwd() / RESULTS_FOLDER


def is_inside_results(folder):
    """False for links or junctions that point somewhere else."""
    expected_root = Path.cwd().resolve() / RESULTS_FOLDER
    return results_root().resolve() == expected_root and folder.resolve().parent == expected_root


def read_marker(folder):
    try:
        record = json.loads((folder / MARKER_NAME).read_text(encoding="utf-8"))
        if record["tool"] != "audit_studio" or not isinstance(record["files"], list):
            return None
        record["created_at"] = datetime.fromisoformat(record["created_at"])
        if record["created_at"].tzinfo is None:
            return None
        return record
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None


def save_files(run_name, contents):
    """Write {file name: text} into the run folder and record what was written."""
    folder = results_root() / run_name
    folder.mkdir(parents=True, exist_ok=True)
    if not is_inside_results(folder):
        raise UnsafeLocation("The run folder points outside audit-results.")
    marker = read_marker(folder)
    own_files = marker["files"] if marker else []
    for name in contents:
        if (folder / name).exists() and name not in own_files:
            raise UnsafeLocation("That run folder holds files the tool did not create. Choose another run name.")
    # The marker is written first, so a crash never leaves unrecorded results behind.
    record = {
        "tool": "audit_studio",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "files": sorted(set(own_files) | set(contents)),
    }
    (folder / MARKER_NAME).write_text(json.dumps(record), encoding="utf-8")
    for name, text in contents.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def delete_expired(now=None):
    """Delete recorded files in runs older than 30 days. Return how many were removed."""
    now = now or datetime.now(timezone.utc)
    root = results_root()
    removed = 0
    if not root.is_dir():
        return removed
    for folder in root.iterdir():
        if not folder.is_dir() or not is_inside_results(folder):
            continue
        marker = read_marker(folder)
        if not marker or now - marker["created_at"] <= MAX_AGE:
            continue
        # Only names the tool itself writes, even if the marker was edited.
        for name in OUTPUT_NAMES:
            target = folder / name
            if name in marker["files"] and target.is_file():
                target.unlink()
                removed += 1
        (folder / MARKER_NAME).unlink()
        if not any(folder.iterdir()):
            folder.rmdir()
    return removed
