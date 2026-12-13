"""A fresh browser profile per scan, and removal of ones left by crashed runs (N-05)."""

import os
import shutil
import tempfile
import time
from pathlib import Path

PREFIX = "martech-scan-profile-"
LOCK_NAME = "owner.lock"


def remove_leftovers():
    for folder in Path(tempfile.gettempdir()).glob(PREFIX + "*"):
        # A link with our prefix could point anywhere, so it is left alone.
        if folder.is_symlink() or os.path.isjunction(folder) or not folder.is_dir():
            continue
        try:
            # Windows refuses to delete a file that is open, so a running scan is safe.
            (folder / LOCK_NAME).unlink(missing_ok=True)
        except OSError:
            continue
        shutil.rmtree(folder, ignore_errors=True)


class Profile:
    def __enter__(self):
        self.folder = Path(tempfile.mkdtemp(prefix=PREFIX))
        self._lock = open(self.folder / LOCK_NAME, "w", encoding="utf-8")
        self.browser_folder = self.folder / "browser"
        self.browser_folder.mkdir()
        self.removed = False
        return self

    def __exit__(self, *exception_details):
        self._lock.close()
        for _ in range(10):
            shutil.rmtree(self.folder, ignore_errors=True)
            if not self.folder.exists():
                self.removed = True
                return
            time.sleep(0.3)  # Windows releases browser files a moment after exit
