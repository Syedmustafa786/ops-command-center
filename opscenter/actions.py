"""Proposed actions wait for a person. One action per incident, not one per day of it."""

import json
import sqlite3
import threading
from datetime import date, timedelta
from typing import Any, Dict, List, Optional

DEDUPE_DAYS = 7


class InvalidAction(RuntimeError):
    """The action is not in a state that allows this."""


class ActionQueue:
    """SQLite-backed queue plus a mock issue tracker."""

    def __init__(self, path: str = ":memory:") -> None:
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS actions (id INTEGER PRIMARY KEY AUTOINCREMENT, anomaly_id TEXT, team TEXT,
                    kind TEXT, day TEXT, title TEXT, cites TEXT, status TEXT, reviewer TEXT, issue TEXT, last_seen TEXT);
                CREATE TABLE IF NOT EXISTS tracker (issue TEXT PRIMARY KEY, title TEXT, team TEXT, action_id INTEGER);
            """)

    def propose(self, action: Dict[str, Any]) -> Optional[int]:
        """Queue an action, unless an existing one already covers this problem.

        An action covers a (team, problem) for as long as the problem keeps recurring within 7 days
        of when it was LAST seen, so a weekly recurring incident yields one ticket, not one per week.
        """
        team, kind, day = action["anomaly_id"].split(".", 2)
        today = date.fromisoformat(day)
        with self.lock:
            rows = self.db.execute("SELECT id, last_seen FROM actions WHERE team = ? AND kind = ? AND status != 'rejected'",
                                   (team, kind)).fetchall()
            for action_id, last_seen in rows:
                if abs((date.fromisoformat(last_seen) - today).days) <= DEDUPE_DAYS:
                    self.db.execute("UPDATE actions SET last_seen = ? WHERE id = ?", (max(last_seen, day), action_id))
                    self.db.commit()
                    return None
            cur = self.db.execute("INSERT INTO actions (anomaly_id, team, kind, day, title, cites, status, last_seen) "
                                  "VALUES (?,?,?,?,?,?,'pending',?)",
                                  (action["anomaly_id"], team, kind, day, action["title"], json.dumps(action["cites"]), day))
            self.db.commit()
            return int(cur.lastrowid)

    def pending(self) -> List[Dict[str, Any]]:
        """Actions waiting for a person."""
        return self._where("status = 'pending'")

    def all(self) -> List[Dict[str, Any]]:
        return self._where("1 = 1")

    def _where(self, cond: str) -> List[Dict[str, Any]]:
        with self.lock:
            rows = self.db.execute(f"SELECT id, anomaly_id, team, title, cites, status, reviewer, issue FROM actions WHERE {cond} ORDER BY id").fetchall()
        keys = ["id", "anomaly_id", "team", "title", "cites", "status", "reviewer", "issue"]
        return [dict(zip(keys, r)) for r in rows]

    def approve(self, action_id: int, reviewer: str) -> str:
        """Create the tracker issue. Exactly once."""
        with self.lock:
            cur = self.db.execute("UPDATE actions SET status = 'approved', reviewer = ? WHERE id = ? AND status = 'pending'",
                                  (reviewer, action_id))
            if cur.rowcount != 1:
                raise InvalidAction(f"action {action_id} is not pending")
            title, team = self.db.execute("SELECT title, team FROM actions WHERE id = ?", (action_id,)).fetchone()
            issue = f"OPS-{100 + action_id}"
            self.db.execute("INSERT INTO tracker VALUES (?,?,?,?)", (issue, title, team, action_id))
            self.db.execute("UPDATE actions SET issue = ? WHERE id = ?", (issue, action_id))
            self.db.commit()
            return issue

    def reject(self, action_id: int, reviewer: str) -> None:
        with self.lock:
            cur = self.db.execute("UPDATE actions SET status = 'rejected', reviewer = ? WHERE id = ? AND status = 'pending'",
                                  (reviewer, action_id))
            self.db.commit()
            if cur.rowcount != 1:
                raise InvalidAction(f"action {action_id} is not pending")

    def tracker(self) -> List[str]:
        with self.lock:
            return [r[0] for r in self.db.execute("SELECT issue FROM tracker ORDER BY issue")]
