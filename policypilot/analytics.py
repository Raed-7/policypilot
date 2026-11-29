"""Question log and answer feedback in SQLite, summarised for the HR insights view."""

import re
import sqlite3
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from policypilot.pipeline import Answer

SCHEMA = """
CREATE TABLE IF NOT EXISTS interactions (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    question TEXT NOT NULL,
    language TEXT NOT NULL,
    search_query TEXT NOT NULL,
    answer TEXT NOT NULL,
    answerable INTEGER NOT NULL,
    confidence REAL NOT NULL,
    topic TEXT,
    section TEXT,
    provider TEXT NOT NULL,
    latency_ms REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS interactions_created ON interactions (created_at);
CREATE TABLE IF NOT EXISTS feedback (
    interaction_id TEXT PRIMARY KEY REFERENCES interactions (id) ON DELETE CASCADE,
    helpful INTEGER NOT NULL,
    comment TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s£$%]", " ", text.lower())).strip()


class InteractionLog:
    """Stores every answered question and any feedback on it.

    One connection is shared behind a lock: writes are tiny and SQLite serialises them anyway.
    """

    def __init__(self, path: str | Path = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.executescript(SCHEMA)

    def record(self, answer: Answer) -> str:
        interaction_id = uuid.uuid4().hex
        first = answer.citations[0] if answer.citations else None
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO interactions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    interaction_id,
                    _now().isoformat(timespec="seconds"),
                    answer.question,
                    answer.language,
                    answer.search_query,
                    answer.answer,
                    int(answer.answerable),
                    answer.confidence,
                    first.title if first else None,
                    (first.heading or (f"Page {first.page}" if first.page else None)) if first else None,
                    answer.provider,
                    answer.latency_ms.get("total", 0.0),
                ),
            )
        return interaction_id

    def add_feedback(self, interaction_id: str, helpful: bool, comment: str = "") -> bool:
        """Record or replace feedback on an answer. Returns False if the interaction does not exist."""
        with self._lock, self._conn:
            if not self._conn.execute("SELECT 1 FROM interactions WHERE id = ?", (interaction_id,)).fetchone():
                return False
            self._conn.execute(
                "INSERT INTO feedback VALUES (?, ?, ?, ?) ON CONFLICT (interaction_id) DO UPDATE SET "
                "helpful = excluded.helpful, comment = excluded.comment, created_at = excluded.created_at",
                (interaction_id, int(helpful), comment.strip(), _now().isoformat(timespec="seconds")),
            )
        return True

    def _rows(self, since: str) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(
                "SELECT i.*, f.helpful, f.comment FROM interactions i LEFT JOIN feedback f ON f.interaction_id = i.id "
                "WHERE i.created_at >= ? ORDER BY i.created_at",
                (since,),
            ).fetchall()

    def insights(self, days: int = 30, limit: int = 10) -> dict:
        start = (_now() - timedelta(days=days)).date()
        rows = self._rows(start.isoformat())
        answered = [r for r in rows if r["answerable"]]
        rated = [r for r in rows if r["helpful"] is not None]

        topics: dict[str, dict] = {}
        for r in answered:
            t = topics.setdefault(r["topic"] or "Other", {"topic": r["topic"] or "Other", "questions": 0, "helpful": 0, "not_helpful": 0})
            t["questions"] += 1
            if r["helpful"] is not None:
                t["helpful" if r["helpful"] else "not_helpful"] += 1

        sections: dict[tuple, int] = {}
        for r in answered:
            if r["section"]:
                sections[(r["topic"], r["section"])] = sections.get((r["topic"], r["section"]), 0) + 1

        gaps: dict[str, dict] = {}
        for r in rows:
            if r["answerable"]:
                continue
            key = _normalise(r["search_query"])
            gap = gaps.setdefault(key, {"question": r["question"], "search_query": r["search_query"], "count": 0, "languages": set()})
            gap["count"] += 1
            gap["question"], gap["last_asked"] = r["question"], r["created_at"]
            gap["languages"].add(r["language"])

        daily = {(start + timedelta(days=i)).isoformat(): {"questions": 0, "unanswered": 0} for i in range(days + 1)}
        for r in rows:
            day = daily.setdefault(r["created_at"][:10], {"questions": 0, "unanswered": 0})
            day["questions"] += 1
            day["unanswered"] += not r["answerable"]

        return {
            "period_days": days,
            "totals": {
                "questions": len(rows),
                "answered": len(answered),
                "unanswered": len(rows) - len(answered),
                "answer_rate": len(answered) / len(rows) if rows else None,
                "rated": len(rated),
                "helpful_rate": sum(r["helpful"] for r in rated) / len(rated) if rated else None,
                "arabic_questions": sum(r["language"] == "ar" for r in rows),
            },
            "topics": sorted(topics.values(), key=lambda t: -t["questions"]),
            "top_sections": [
                {"topic": topic, "section": section, "questions": n}
                for (topic, section), n in sorted(sections.items(), key=lambda kv: -kv[1])[:limit]
            ],
            "unanswered": [
                {**g, "languages": sorted(g["languages"])}
                for g in sorted(gaps.values(), key=lambda g: (g["count"], g["last_asked"]), reverse=True)[: limit * 2]
            ],
            "not_helpful": [
                {"question": r["question"], "answer": r["answer"], "comment": r["comment"], "topic": r["topic"], "asked_at": r["created_at"]}
                for r in reversed(rated)
                if not r["helpful"]
            ][:limit],
            "daily": [{"date": d, **v} for d, v in sorted(daily.items())],
        }
