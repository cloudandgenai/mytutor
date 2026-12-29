"""What the app needs from outside. Adapters implement these; the config decides which one is used."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..domain.book import Chapter, Passage
from ..domain.lessons import Lesson
from ..domain.question import Question, Status
from ..domain.tutor import Reply, Session


@dataclass(frozen=True)
class WrittenLine:
    text: str
    sure: bool
    picture: str = ""  # data URL of the cropped line, when available


@dataclass(frozen=True)
class PhotoReading:
    lines: list[WrittenLine]
    skipped: int = 0  # lines that are words or drawings, not maths


@dataclass
class Record:
    question_id: str
    status: Status = "new"
    tries: int = 0
    hints: int = 0
    mistakes: dict[str, int] = field(default_factory=dict)
    understood_on: str = ""


class PhotoError(ValueError):
    """The photo can't be used; the message is for the student."""


class BookError(ValueError):
    """The book file can't be used; the message says why."""


class PhotoReader(Protocol):
    problem: str  # why the engine chosen in the config is not in use, or empty

    def read(self, photo: bytes, question: Question) -> PhotoReading: ...


class Voice(Protocol):
    """Rewords a reply, or answers something the rules did not understand. None means: keep the original."""

    problem: str

    def reword(self, session: Session, heard: str, reply: Reply, passages: list[Passage]) -> Reply | None: ...


class BookReader(Protocol):
    def add(self, data: bytes, chapter: str) -> list[Chapter]: ...  # no chapter number: find it in the PDF
    def again(self, chapter: str) -> Chapter | None: ...  # from the PDF kept earlier
    def picture(self, chapter: str, position: int) -> bytes | None: ...  # a page as JPEG


class Store(Protocol):
    def save_chapter(self, chapter: str, title: str, content: Chapter) -> None: ...
    def chapters(self) -> list[tuple[str, str]]: ...
    def questions(self, chapter: str) -> list[Question]: ...
    def question(self, ident: str) -> Question | None: ...
    def lessons(self, chapter: str) -> list[Lesson]: ...
    def passages(self, chapter: str) -> list[Passage]: ...
    def record(self, ident: str) -> Record: ...
    def records(self) -> dict[str, Record]: ...
    def save_record(self, record: Record) -> None: ...
