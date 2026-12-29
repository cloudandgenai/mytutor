"""Questions, book passages and progress in one local SQLite file."""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import asdict, replace
from pathlib import Path

from ..app.ports import Record
from ..domain.book import Chapter, Passage
from ..domain.lessons import Lesson, LessonPage
from ..domain.question import Question, skill_of

SCHEMA = """
CREATE TABLE IF NOT EXISTS chapter (id TEXT PRIMARY KEY, title TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS question
  (id TEXT PRIMARY KEY, chapter TEXT NOT NULL, place INTEGER NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS passage
  (chapter TEXT NOT NULL, place INTEGER NOT NULL, page TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS lesson (chapter TEXT NOT NULL, place INTEGER NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS record (question_id TEXT PRIMARY KEY, data TEXT NOT NULL);
"""


def _question(data: str) -> Question:
    """The skill is worked out again, so chapters added earlier follow the current rules."""
    q = Question(**json.loads(data))
    return replace(q, skill=skill_of(q.kind, q.start)) if q.start else q


class SqliteStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def _all(self, sql: str, *values: str) -> list[tuple[str, ...]]:
        with self._lock:
            return self._db.execute(sql, values).fetchall()

    def save_chapter(self, chapter: str, title: str, content: Chapter) -> None:
        """Replaces this chapter's questions, passages and lessons; progress is kept."""
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO chapter VALUES (?, ?)", (chapter, title))
            self._db.execute("DELETE FROM question WHERE chapter = ?", (chapter,))
            self._db.execute("DELETE FROM passage WHERE chapter = ?", (chapter,))
            self._db.execute("DELETE FROM lesson WHERE chapter = ?", (chapter,))
            self._db.executemany("INSERT INTO question VALUES (?, ?, ?, ?)", [
                (q.id, chapter, i, json.dumps(asdict(q))) for i, q in enumerate(content.questions)])
            self._db.executemany("INSERT INTO passage VALUES (?, ?, ?, ?)", [
                (chapter, i, p.page, p.text) for i, p in enumerate(content.passages)])
            self._db.executemany("INSERT INTO lesson VALUES (?, ?, ?)", [
                (chapter, i, json.dumps(asdict(x))) for i, x in enumerate(content.lessons)])

    def chapters(self) -> list[tuple[str, str]]:
        return [(row[0], row[1]) for row in self._all("SELECT id, title FROM chapter ORDER BY CAST(id AS INTEGER), id")]

    def questions(self, chapter: str) -> list[Question]:
        rows = self._all("SELECT data FROM question WHERE chapter = ? ORDER BY place", chapter)
        return [_question(row[0]) for row in rows]

    def question(self, ident: str) -> Question | None:
        rows = self._all("SELECT data FROM question WHERE id = ?", ident)
        return _question(rows[0][0]) if rows else None

    def lessons(self, chapter: str) -> list[Lesson]:
        rows = [json.loads(row[0]) for row in
                self._all("SELECT data FROM lesson WHERE chapter = ? ORDER BY place", chapter)]
        return [Lesson(**{**x, "pages": [LessonPage(**p) for p in x["pages"]]}) for x in rows]

    def passages(self, chapter: str) -> list[Passage]:
        return [Passage(row[0], row[1]) for row in
                self._all("SELECT page, text FROM passage WHERE chapter = ? ORDER BY place", chapter)]

    def record(self, ident: str) -> Record:
        rows = self._all("SELECT data FROM record WHERE question_id = ?", ident)
        return Record(**json.loads(rows[0][0])) if rows else Record(ident)

    def records(self) -> dict[str, Record]:
        return {row[0]: Record(**json.loads(row[1])) for row in self._all("SELECT question_id, data FROM record")}

    def save_record(self, record: Record) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO record VALUES (?, ?)",
                             (record.question_id, json.dumps(asdict(record))))
