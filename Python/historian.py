"""Simple data historian built on SQLite (standard library, no extra install).

Two tables:  samples(t, tag, value)  and  events(t, alarm_id, tag, event, priority, value, message).
"""
from __future__ import annotations

import csv
import sqlite3
import threading


class Historian:
    def __init__(self, path: str = ":memory:"):
        # check_same_thread=False because Streamlit may run reruns on different threads
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.execute("CREATE TABLE IF NOT EXISTS samples (t REAL, tag TEXT, value REAL)")
            self._db.execute("CREATE INDEX IF NOT EXISTS ix_samples ON samples(tag, t)")
            self._db.execute("CREATE TABLE IF NOT EXISTS events (t REAL, alarm_id TEXT, tag TEXT, "
                             "event TEXT, priority TEXT, value REAL, message TEXT)")
            self._db.commit()

    def clear(self) -> None:
        with self._lock:
            self._db.execute("DELETE FROM samples")
            self._db.execute("DELETE FROM events")
            self._db.commit()

    def log_samples(self, t: float, values: dict) -> None:
        rows = []
        for tag, v in values.items():
            if v is None or tag.startswith("_"):
                continue
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            if fv != fv:             # NaN is stored as NULL (bad quality)
                fv = None
            rows.append((t, tag, fv))
        with self._lock:
            self._db.executemany("INSERT INTO samples VALUES (?,?,?)", rows)
            self._db.commit()

    def log_events(self, events: list) -> None:
        if not events:
            return
        rows = [(e["t"], e["alarm_id"], e["tag"], e["event"], e["priority"], e["value"], e["message"])
                for e in events]
        with self._lock:
            self._db.executemany("INSERT INTO events VALUES (?,?,?,?,?,?,?)", rows)
            self._db.commit()

    def tags(self) -> list:
        with self._lock:
            return [r[0] for r in self._db.execute("SELECT DISTINCT tag FROM samples ORDER BY tag")]

    def query(self, tag: str, t0: float = 0.0, t1: float = 1e18) -> list:
        """Return [(t, value), ...] for one tag between t0 and t1 (inclusive)."""
        with self._lock:
            cur = self._db.execute("SELECT t, value FROM samples WHERE tag=? AND t>=? AND t<=? ORDER BY t",
                                   (tag, t0, t1))
            return cur.fetchall()

    def events(self, limit: int = 200) -> list:
        with self._lock:
            cur = self._db.execute("SELECT t, alarm_id, tag, event, priority, value, message "
                                   "FROM events ORDER BY t DESC, rowid DESC LIMIT ?", (limit,))
            cols = ["t", "alarm_id", "tag", "event", "priority", "value", "message"]
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def count(self) -> dict:
        with self._lock:
            n_s = self._db.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
            n_e = self._db.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        return {"samples": n_s, "events": n_e}

    def export_csv(self, samples_path: str, events_path: str) -> None:
        """Export wide-format samples (one column per tag) and the event table to CSV files."""
        tags = self.tags()
        with self._lock:
            rows = self._db.execute("SELECT t, tag, value FROM samples ORDER BY t").fetchall()
        table: dict = {}
        for t, tag, v in rows:
            table.setdefault(t, {})[tag] = v
        with open(samples_path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t_s"] + tags)
            for t in sorted(table):
                w.writerow([t] + ["" if table[t].get(tg) is None else f"{table[t][tg]:.4f}" for tg in tags])
        with open(events_path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t_s", "alarm_id", "tag", "event", "priority", "value", "message"])
            for e in reversed(self.events(limit=10 ** 9)):
                w.writerow([e["t"], e["alarm_id"], e["tag"], e["event"], e["priority"],
                            "" if e["value"] is None else f"{e['value']:.4f}", e["message"]])

    def close(self) -> None:
        with self._lock:
            self._db.close()
