"""Finds the chapters in a textbook PDF and the lessons in a chapter from their headings."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from .question import Question
from .read_aloud import sentences

NUMBERED = re.compile(r"(\d{1,2})\.(\d{1,2})\s+(\S.*)")
READER = 2  # raise it when lessons are read in a better way: kept PDFs are then read again at the next start
SMALL = {"a", "an", "and", "the", "of", "in", "or", "to", "but", "by", "for", "with"}


@dataclass(frozen=True)
class Heading:
    text: str
    size: float
    at: float  # how far down the page, 0 to 1


@dataclass(frozen=True)
class LessonPage:
    page: str  # as printed
    position: int  # in the PDF, from 1
    sentences: list[str]


@dataclass(frozen=True)
class Lesson:
    id: str  # "6.1"
    title: str
    first: int  # printed page numbers
    last: int
    topics: list[str] = field(default_factory=list)
    late: bool = False  # starts in the lower half of its first page
    pages: list[LessonPage] = field(default_factory=list)
    reader: int = 0  # the READER that made it


@dataclass(frozen=True)
class Part:
    """One chapter's place in the file; pages are positions in the PDF, from 1."""

    number: str
    title: str
    first: int
    last: int


def _title(text: str) -> str:
    words = text.lower().split()
    return " ".join(w if i and w in SMALL else w[:1].upper() + w[1:] for i, w in enumerate(words))


def find_chapters(headings: Mapping[int, list[Heading]], pages: int) -> list[Part]:
    """A chapter opens with a page showing a huge number beside a large title. The answers page at its end repeats
    the number, so only a new number counts."""
    starts: list[tuple[str, str, int]] = []
    for page in sorted(headings):
        large = [h for h in headings[page] if h.size >= 24]
        number = next((h.text for h in large if re.fullmatch(r"\d{1,2}", h.text)), "")
        words = [h.text for h in large if re.search(r"[A-Za-z]{2}", h.text)]
        if number and words and all(number != seen for seen, _, _ in starts):
            starts.append((number, _title(" ".join(words)), page))
    ends = [first - 1 for _, _, first in starts[1:]] + [pages]
    return [Part(number, title, first, last) for (number, title, first), last in zip(starts, ends, strict=False)]


def find_lessons(headings: Mapping[int, list[Heading]], first: int, last: int, offset: int, title: str,
                 chapter: str) -> list[Lesson]:
    """Lessons are headings numbered like 6.1; smaller headings under them are topics."""
    found: list[tuple[str, str, int, bool, list[str]]] = []
    for page in range(first, last + 1):
        before: Heading | None = None
        for h in headings.get(page, []):
            match = NUMBERED.match(h.text) if h.size >= 15 else None
            if match and match[1] == chapter:
                found.append((f"{match[1]}.{match[2]}", match[3], page, h.at > 0.5, []))
            elif found and before and NUMBERED.match(before.text) and h.size == before.size and h.at - before.at < 0.04:
                ident, start, *rest = found[-1]
                found[-1] = (ident, f"{start} {h.text}", *rest)  # type: ignore[assignment]  # a title on two lines
            elif found and 13.5 <= h.size < 15.5 and re.search(r"[A-Za-z]{3}", h.text):
                found[-1][4].append(h.text)
            before = h
    if not found:
        return [Lesson(chapter, title, first + offset, last + offset)]
    lessons = []
    for i, (ident, name, page, late, topics) in enumerate(found):
        ends = max(page, found[i + 1][2] - (not found[i + 1][3])) if i + 1 < len(found) else last
        begins = first if i == 0 else page
        lessons.append(Lesson(ident, name, begins + offset, ends + offset, topics, late and i > 0))
    return lessons


def with_pages(lessons: list[Lesson], lines: Mapping[int, list[str]],
               headings: Mapping[int, list[Heading]], offset: int) -> list[Lesson]:
    """Adds what to read on each page. A page shared by two lessons is cut at the heading."""
    def cut(page: list[str], ident: str, missing: int) -> int:
        return next((i for i, line in enumerate(page) if line.startswith(f"{ident} ")), missing)

    out = []
    for i, lesson in enumerate(lessons):
        pages = []
        for printed in range(lesson.first, lesson.last + 1):
            page = lines.get(printed - offset, [])
            start = cut(page, lesson.id, 0) if i and printed == lesson.first else 0
            end = cut(page, lessons[i + 1].id, len(page)) if i + 1 < len(lessons) else len(page)
            titles = [h.text for h in headings.get(printed - offset, [])]
            pages.append(LessonPage(str(printed), printed - offset, sentences(page[start:end], titles)))
        out.append(replace(lesson, pages=pages, reader=READER))
    return out


def lesson_of(page: str, lessons: list[Lesson]) -> str:
    """The lesson a printed page belongs to. A lesson that starts low on a page doesn't own that page."""
    if not page.isdigit():
        return ""
    owned = [x for x in lessons if x.first + x.late <= int(page)]
    return owned[-1].id if owned else ""


def place_questions(questions: list[Question], lessons: list[Lesson]) -> dict[str, str]:
    """Question id -> lesson id. Practice questions have no page, so they join the lesson that uses
    the same skill most."""
    placed = {q.id: lesson_of(q.page, lessons) for q in questions}
    uses: dict[str, Counter[str]] = {}
    for q in questions:
        if q.start and placed[q.id]:
            uses.setdefault(q.skill, Counter())[placed[q.id]] += 1
    for q in questions:
        if not placed[q.id] and q.skill in uses:
            placed[q.id] = uses[q.skill].most_common(1)[0][0]
    return placed
