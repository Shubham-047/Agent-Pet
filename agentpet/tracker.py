"""The watcher: every few seconds, note which app/window is in front."""
import ctypes
import threading
from datetime import datetime, timedelta

import psutil
import win32gui
import win32process

from . import config


class _LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def idle_seconds() -> float:
    """Seconds since the last mouse or keyboard input."""
    info = _LastInputInfo()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    ticks = ctypes.windll.kernel32.GetTickCount()
    return ((ticks - info.dwTime) & 0xFFFFFFFF) / 1000.0


def active_window() -> tuple[str, str] | None:
    """(process name, window title) of the window in front, or None."""
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return None
    title = win32gui.GetWindowText(hwnd).strip()
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        app = psutil.Process(pid).name()
    except Exception:
        app = "unknown"
    return app, title


def _is_private(app: str, title: str) -> bool:
    title = title.lower()
    return app.lower() in config.PRIVATE_APPS or any(k in title for k in config.PRIVATE_KEYWORDS)


class Tracker(threading.Thread):
    """Background thread that writes 'sessions' (same app + title in a row) to storage."""

    def __init__(self, storage):
        super().__init__(daemon=True, name="tracker")
        self.storage = storage
        self.paused = False
        self.is_idle = False
        self._stop_event = threading.Event()
        self._session_id = None
        self._session_start = None
        self._key = None
        self._last_tick = None

    def stop(self):
        self._stop_event.set()
        self.join(timeout=config.POLL_SECONDS + 2)

    def run(self):
        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception as exc:  # never let one bad read kill the watcher
                print(f"[tracker] {exc}")
            self._stop_event.wait(config.POLL_SECONDS)

    def _reset(self):
        self._session_id = None
        self._key = None

    def _tick(self):
        now = datetime.now().replace(microsecond=0)

        # Computer slept / tracker stalled, or a new day began: don't stretch the old session.
        if self._last_tick and (
            (now - self._last_tick).total_seconds() > config.POLL_SECONDS * 3
            or now.date() != self._last_tick.date()
        ):
            self._reset()
        self._last_tick = now

        if self.paused:
            self._reset()
            return

        idle_for = idle_seconds()
        self.is_idle = idle_for >= config.IDLE_SECONDS
        if self.is_idle:
            key = ("Away", "", True)
        else:
            win = active_window()
            if win is None:
                key = ("Desktop", "", False)
            else:
                app, title = win
                if _is_private(app, title):
                    title = "[private]"
                key = (app, title[:200], False)

        if self._session_id and key == self._key:
            self.storage.extend_session(self._session_id, now)
            return

        start = now
        if self._session_id:
            if key[2] and not self._key[2]:
                # You actually left IDLE_SECONDS ago: start "Away" from then.
                start = max(now - timedelta(seconds=idle_for), self._session_start)
            self.storage.extend_session(self._session_id, start)
        self._session_id = self.storage.start_session(start, *key)
        self._session_start = start
        self._key = key
