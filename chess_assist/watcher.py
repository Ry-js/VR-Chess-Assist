"""Watch a screenshot folder for shots taken after the app started."""

from __future__ import annotations

import os
import threading
import time

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def _is_image(name):
    return os.path.splitext(name)[1].lower() in IMAGE_EXTS


def read_file_fully(path, timeout_s=8.0):
    """Wait until the file stops growing, then read every byte."""
    deadline = time.time() + timeout_s
    last_size = -1
    stable = 0
    while time.time() < deadline:
        try:
            size = os.path.getsize(path)
        except OSError:
            time.sleep(0.05)
            continue
        if size > 0 and size == last_size:
            stable += 1
            if stable >= 3:
                break
        else:
            stable = 0
            last_size = size
        time.sleep(0.08)
    else:
        raise OSError("Screenshot was still being written: " + path)

    with open(path, "rb") as handle:
        data = handle.read()
    if not data or len(data) != last_size:
        raise OSError("Screenshot read was incomplete: " + path)
    return data


class ScreenshotWatcher:
    def __init__(self, folder, on_image, on_status=None):
        self.folder = folder
        self.on_image = on_image
        self.on_status = on_status
        self._seen_at_start = set()
        self._handled = set()
        self._stop = threading.Event()
        self._thread = None
        self._snapshot_existing()

    def _snapshot_existing(self):
        self._seen_at_start = set()
        if not os.path.isdir(self.folder):
            return
        try:
            names = os.listdir(self.folder)
        except OSError:
            return
        for name in names:
            if _is_image(name):
                self._seen_at_start.add(name)

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="screenshot-watch", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def set_folder(self, folder):
        self.folder = folder
        self._handled = set()
        self._snapshot_existing()

    def _loop(self):
        while not self._stop.is_set():
            try:
                self._poll()
            except Exception:
                pass
            self._stop.wait(0.08)

    def _poll(self):
        folder = self.folder
        if not folder or not os.path.isdir(folder):
            return
        candidates = []
        try:
            names = os.listdir(folder)
        except OSError:
            return
        for name in names:
            # Files already in the folder when watching started stay untouched.
            # A newly copied screenshot keeps its old modified time, so age is not used.
            if not _is_image(name) or name in self._seen_at_start or name in self._handled:
                continue
            path = os.path.join(folder, name)
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            candidates.append((mtime, path, name))
        if not candidates:
            return
        candidates.sort()
        _mtime, path, name = candidates[-1]
        # Leave older new shots in place. Only the newest one is processed.
        for _m, _p, other in candidates[:-1]:
            self._handled.add(other)
        if self.on_status:
            self.on_status("Found %s. Reading the screenshot." % name)
        try:
            data = read_file_fully(path)
        except OSError:
            return
        # Process first. Delete only after that processing returns.
        self.on_image(path, data)
        self._handled.add(name)
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass
