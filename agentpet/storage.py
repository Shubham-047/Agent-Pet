"""The pet's diary: a small SQLite database on your own computer."""
import sqlite3
import threading
from datetime import date, datetime, time, timedelta
from pathlib import Path


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


class Storage:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS sessions (
                       id    INTEGER PRIMARY KEY AUTOINCREMENT,
                       start TEXT NOT NULL,
                       end   TEXT NOT NULL,
                       app   TEXT NOT NULL,
                       title TEXT NOT NULL,
                       idle  INTEGER NOT NULL DEFAULT 0
                   )"""
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_start ON sessions(start)")

    def start_session(self, start: datetime, app: str, title: str, idle: bool) -> int:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "INSERT INTO sessions (start, end, app, title, idle) VALUES (?, ?, ?, ?, ?)",
                (_iso(start), _iso(start), app, title, int(idle)),
            )
            return cur.lastrowid

    def extend_session(self, session_id: int, end: datetime) -> None:
        with self._lock, self._conn:
            self._conn.execute("UPDATE sessions SET end = ? WHERE id = ?", (_iso(end), session_id))

    def sessions_for_day(self, day: date) -> list[dict]:
        start = datetime.combine(day, time.min)
        end = start + timedelta(days=1)
        with self._lock:
            rows = self._conn.execute(
                "SELECT start, end, app, title, idle FROM sessions "
                "WHERE start >= ? AND start < ? ORDER BY start",
                (_iso(start), _iso(end)),
            ).fetchall()
        return [
            {
                "start": datetime.fromisoformat(r["start"]),
                "end": datetime.fromisoformat(r["end"]),
                "app": r["app"],
                "title": r["title"],
                "idle": bool(r["idle"]),
            }
            for r in rows
        ]

    def active_seconds(self, day: date) -> float:
        return sum(
            (s["end"] - s["start"]).total_seconds()
            for s in self.sessions_for_day(day)
            if not s["idle"]
        )
