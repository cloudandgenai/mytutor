"""The use cases: import a chapter, start a question, look at work, talk, and keep progress."""

from __future__ import annotations

import threading
import uuid
from collections import Counter, OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from ..domain.book import Chapter, Passage
from ..domain.guide import Guide, Place
from ..domain.lessons import READER, Lesson, place_questions
from ..domain.progress import combine, status_now
from ..domain.question import Question, kind_of, skill_of
from ..domain.read_aloud import aloud, printed
from ..domain.search import search
from ..domain.spoken import intent
from ..domain.tutor import Beat, Reply, Session, Tutor
from .ports import BookReader, PhotoReader, PhotoReading, Record, Store, Voice

MAX_SESSIONS = 50


class NotFound(LookupError):
    """The message is for the student."""


@dataclass(frozen=True)
class Turn:
    session: Session
    reply: Reply


def practice_chapter(content: dict[str, Any]) -> list[Question]:
    chapter = str(content["chapter"])
    out = []
    for i, start in enumerate(content["practice"], 1):
        kind = kind_of(start)
        verb = {"expand": "Expand", "evaluate": "Work out", "solve": "Solve"}[kind]
        out.append(Question(f"{chapter}-practice-{i}", chapter, f"{verb} {start}", start, kind,
                            skill=skill_of(kind, start)))
    return out


class TutorService:
    def __init__(self, tutor: Tutor, store: Store, photos: PhotoReader, books: BookReader,
                 practice: list[dict[str, Any]], voice: Voice | None = None,
                 today: Callable[[], date] = date.today) -> None:
        self.tutor, self.store, self.photos, self.books = tutor, store, photos, books
        self.practice, self.voice, self.today = practice, voice, today
        self.guide = Guide(tutor)
        self._sessions: OrderedDict[str, Session] = OrderedDict()
        self._lock = threading.Lock()
        self.reading = ""  # the chapter whose lessons are being looked for
        known = {chapter for chapter, _ in store.chapters()}
        for content in practice:
            if str(content["chapter"]) not in known:
                store.save_chapter(str(content["chapter"]), content["title"], Chapter(practice_chapter(content), []))

    def notice(self) -> str:
        """Tells the parent when an LLM is switched on but the offline engine had to answer."""
        return " ".join(p for p in (self.photos.problem, self.voice.problem if self.voice else "") if p)

    # --- books and questions ---------------------------------------------------------------------

    def import_book(self, data: bytes, chapter: str) -> list[dict[str, Any]]:
        """Adds every chapter found in the file and says what each one holds."""
        out = []
        for content in self.books.add(data, chapter):
            self._save(content)
            out.append({"id": content.number, "lessons": len(content.lessons), "questions": len(content.questions),
                        "flagged": sum(q.trust == "flagged" for q in content.questions)})
        return out

    def _save(self, content: Chapter) -> None:
        own = next((c for c in self.practice if str(c["chapter"]) == content.number), None)
        title = own["title"] if own else content.title or f"Chapter {content.number}"
        questions = [*(practice_chapter(own) if own else []), *content.questions]
        self.store.save_chapter(content.number, title, replace(content, questions=questions))

    def find_missing_lessons(self) -> None:
        """Chapters without lessons, or read by an older version, are read again from the kept PDF. Progress stays."""
        for chapter, _ in self.store.chapters():
            if not any(x.reader == READER for x in self.store.lessons(chapter)):
                self.reading = chapter
                try:
                    if content := self.books.again(chapter):
                        self._save(content)
                finally:
                    self.reading = ""

    def chapters(self) -> list[dict[str, Any]]:
        records = self.store.records()
        out = []
        for chapter, title in self.store.chapters():
            questions, lessons = self.store.questions(chapter), self.store.lessons(chapter)
            placed = place_questions(questions, lessons)
            shown = [{**q.__dict__, "answer": "", "lesson": placed[q.id],
                      "status": records[q.id].status if q.id in records else "new"}
                     for q in questions if q.trust != "flagged"]
            out.append({"id": chapter, "title": title, "questions": shown, "reading": self.reading == chapter,
                        "lessons": [{"id": x.id, "title": x.title, "first": x.first, "last": x.last,
                                     "topics": x.topics} for x in lessons],
                        "review": [q.__dict__ for q in questions if q.trust == "flagged"]})
        return out

    def learn(self, chapter: str, lesson: str) -> list[dict[str, Any]]:
        """The steps of a lesson: each book page with the sentences to read, then a worked example when there is one."""
        found, typical = self._lesson(chapter, lesson)
        steps: list[dict[str, Any]] = [
            {"page": p.page, "position": p.position, "beats": [Beat(aloud(s), printed(s)) for s in p.sentences]}
            for p in found.pages]
        if typical:
            steps.append({"page": "", "position": 0, "beats": self.tutor.teach(Session("", typical)).beats})
        return steps

    def _lesson(self, chapter: str, lesson: str) -> tuple[Lesson, Question | None]:
        """The lesson and a question that is typical for it, if it has any to work out."""
        lessons, questions = self.store.lessons(chapter), self.store.questions(chapter)
        found = next((x for x in lessons if x.id == lesson), None)
        if found is None:
            raise NotFound("That lesson isn't here any more.")
        placed = place_questions(questions, lessons)
        skills = Counter(q.skill for q in questions if q.start and placed[q.id] == lesson)
        if not skills:
            return found, None
        skill = max(skills, key=lambda k: (not k.startswith("number"), skills[k]))  # the rule before its shortcuts
        return found, next(q for q in questions if q.start and q.skill == skill)

    def ask(self, chapter: str, lesson: str, text: str, position: int, sentence: int) -> Reply:
        """A question about the page. Nothing is added to the progress record."""
        found, typical = self._lesson(chapter, lesson)
        place = Place(found, position, sentence)
        reply = self.guide.answer(text, place, self.store.lessons(chapter), self.store.questions(chapter), typical)
        if self.voice:
            page = [Passage(p.page, " ".join(p.sentences)) for p in found.pages if p.position == position]
            session = Session("", Question("", chapter, f"A question about the lesson {found.title}"))
            passages = [*page, *search(self.store.passages(chapter), text)]
            reply = self.voice.reword(session, text, reply, passages) or reply
        return reply

    def picture(self, chapter: str, position: int) -> bytes:
        found = self.books.picture(chapter, position)
        if found is None:
            raise NotFound("That page isn't in the book file.")
        return found

    # --- a question ------------------------------------------------------------------------------

    def start(self, question_id: str) -> Turn:
        question = self.store.question(question_id)
        if question is None:
            raise NotFound("That question isn't here any more.")
        session = Session(uuid.uuid4().hex[:12], question)
        with self._lock:
            self._sessions[session.id] = session
            while len(self._sessions) > MAX_SESSIONS:
                self._sessions.popitem(last=False)
        return Turn(session, self.tutor.greet(session, self._past_mistake(question)))

    def _past_mistake(self, question: Question) -> str:
        """The mistake made most often before in questions that practise the same skill."""
        counts: Counter[str] = Counter()
        records = self.store.records()
        for q in self.store.questions(question.chapter):
            if q.skill == question.skill and q.id in records and records[q.id].status != "mastered":
                counts.update(records[q.id].mistakes)
        counts.pop("unknown", None)
        return counts.most_common(1)[0][0] if counts else ""

    def session(self, session_id: str) -> Session:
        with self._lock:
            session = self._sessions.get(session_id)
        if session is None:
            raise NotFound("This lesson has ended. Open the question again.")
        return session

    def read_photo(self, session_id: str, photo: bytes) -> PhotoReading:
        return self.photos.read(photo, self.session(session_id).question)

    def check(self, session_id: str, lines: list[str]) -> Turn:
        session = self.session(session_id)
        reply = self.tutor.look_at(session, [line for line in lines if line.strip()])
        return self._finish_turn(session, "", reply)

    def say(self, session_id: str, text: str) -> Turn:
        session = self.session(session_id)
        if intent(text) == "book" and session.expect is None:
            reply = self._from_book(session, text)
        else:
            reply = self.tutor.hear(session, text)
        return self._finish_turn(session, text, reply)

    def _from_book(self, session: Session, text: str) -> Reply:
        found = self._passages(session, text)
        if not found:
            return Reply([self.tutor.phrase(session, "book_none")])
        note = {"type": "note", "text": found[0].text}
        return Reply([self.tutor.phrase(session, "book", note, page=found[0].page)])

    def _passages(self, session: Session, text: str) -> list[Passage]:
        topic = f"{text} {session.question.skill.replace('_', ' ')}"
        return search(self.store.passages(session.question.chapter), topic)

    def _finish_turn(self, session: Session, heard: str, reply: Reply) -> Turn:
        self._remember(session)
        if self.voice:
            reply = self.voice.reword(session, heard, reply, self._passages(session, heard)) or reply
        return Turn(session, reply)

    def _remember(self, s: Session) -> None:
        record: Record = self.store.record(s.question.id)
        today = self.today().isoformat()
        now = status_now(s)
        if s.attempts == 1 and not s.counted:
            record.tries, s.counted = record.tries + 1, True
        if s.mistake and (s.wrong_line, s.written) != s.recorded:
            record.mistakes[s.mistake] = record.mistakes.get(s.mistake, 0) + 1
            s.recorded = (s.wrong_line, s.written)
        record.hints = max(record.hints, s.hints)
        record.status = combine(record.status, now, record.understood_on, today)
        if now == "understood" and not record.understood_on:
            record.understood_on = today
        self.store.save_record(record)
