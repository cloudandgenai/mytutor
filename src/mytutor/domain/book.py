"""Textbook lines -> questions with their book answers, and passages to look things up in.

Every machine-checkable question gets a trust level: 'verified' (algebra agrees with the book), 'computed' (the book
gives no usable answer), 'flagged' (they disagree, so a person should look) or 'discuss' (open-ended)."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field

from .checker import is_finished
from .expr import Add, MathError, Mul, Node, Pow, expanded, parse, plain, same, symbols, walk
from .lessons import Heading, Lesson, find_lessons, with_pages
from .question import Question, kind_of, skill_of
from .read_aloud import without_noise

ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"]
MARKER = re.compile(r"\((i{1,3}|iv|vi{0,3}|ix)\)")
TASK = re.compile(r"\b(expand|products?|evaluate|find|compute|calculate|simplify|multiply|use)\b", re.I)
OPEN_ENDED = re.compile(r"\b(which|examples?|explain|justify|pattern|observe|verify|remainder|identify|draw|area|"
                        r"greater|larger|remains|changes)\b", re.I)  # fmt: skip
STARTS = re.compile(r"^(\d{1,2}\.\s|Expand|Use |Evaluate|What |Will |Which |How |Write |Find |Can |Is |Do )")
SMALL_WORDS = {"to", "is", "or", "of", "in", "by", "if", "an", "as", "be", "we", "do", "it", "at", "so", "on",
               "sq", "ft"}


@dataclass
class RawQuestion:
    page: str
    number: str
    text: list[str] = field(default_factory=list)
    answer: list[str] = field(default_factory=list)
    answered: bool = False


@dataclass(frozen=True)
class Passage:
    page: str
    text: str


@dataclass(frozen=True)
class Chapter:
    questions: list[Question]
    passages: list[Passage]
    lessons: list[Lesson] = field(default_factory=list)
    number: str = ""
    title: str = ""


def split_raw(lines: list[str]) -> list[RawQuestion]:
    """The answer section, cut into questions. It starts at the first 'Page No.' heading."""
    out: list[RawQuestion] = []
    page, current = "", None
    for line in lines:
        if heading := re.match(r"Page No\.?\s*(\d+)", line):
            page, current = heading[1], None
            continue
        if not page or re.fullmatch(r"[\d\s.]*|Figure it Out", line):
            continue
        answer = re.match(r"Ans\.?\s*(.*)", line)
        if answer and current:
            current.answered = True
            current.answer.append(answer[1])
            continue
        if current is None or (STARTS.match(line) and (current.answered or re.match(r"\d{1,2}\.\s", line))):
            number = re.match(r"(\d{1,2})\.\s", line)
            current = RawQuestion(page, number[1] if number else "")
            out.append(current)
        (current.answer if current.answered else current.text).append(line)
    return out


def split_parts(text: str) -> tuple[str, dict[str, str]]:
    """('Expand', {'i': ..., 'ii': ...}); no parts gives an empty dict."""
    marks = [m for m in MARKER.finditer(text) if m[1] in ROMAN]
    parts: dict[str, str] = {}
    for mark, following in zip(marks, [*marks[1:], None], strict=False):
        parts.setdefault(mark[1], text[mark.end() : following.start() if following else len(text)].strip())
    return (text[: marks[0].start()].strip() if marks else text), parts


def maths_in(text: str) -> list[Node]:
    """Every readable piece of maths in a sentence that contains an operation."""
    found = []
    for piece in re.split(r"[A-Za-z]{3,}|\b\d[A-Z]\b|[,;:?!=]|\.(?!\d)", text):
        words = re.split(r"\b(" + "|".join(SMALL_WORDS) + r")\b", piece)
        for run in words[::2]:
            try:
                node = parse(run)
            except MathError:
                continue
            if any(isinstance(n, Pow | Mul | Add) for n in walk(node)):
                found.append(node)
    return found


def _answers_in(text: str) -> list[Node]:
    out = []
    for piece in re.split(r"[A-Za-z]{3,}|[=,;]|\.(?!\d)|\s{3,}", text):
        try:
            out.append(parse(piece))
        except MathError:
            continue
    return out


def _judge(start: Node, answer_text: str) -> tuple[str, str]:
    """(trust, final answer)"""
    ours = plain(expanded(start))
    if not answer_text.strip():
        return "computed", ours
    answers = _answers_in(answer_text)
    kind = kind_of(plain(start))
    finals = [a for a in answers if same(a, start) and not is_finished(kind, a)]
    if finals:
        return "verified", plain(finals[-1])
    return "flagged", ours


def _worth_asking(start: Node) -> bool:
    return bool(is_finished(kind_of(plain(start)), start)) and len(symbols(start)) <= 4


def to_questions(raw: RawQuestion, chapter: str) -> list[Question]:
    text, answer = " ".join(raw.text), " ".join(raw.answer)
    text = re.sub(r"^\d{1,2}\.\s*", "", text)
    ident = f"{chapter}-p{raw.page}" + (f"-q{raw.number}" if raw.number else "")
    intro, parts = split_parts(text)
    _, answers = split_parts(answer)
    items: list[tuple[str, Node, str]] = []
    if TASK.search(text) and not OPEN_ENDED.search(intro):
        if parts:
            for name, part in parts.items():
                runs = maths_in(part)
                if runs:
                    items.append((name, runs[0], answers.get(name, "" if answers else answer)))
        else:
            runs = maths_in(text)
            for i, node in enumerate(runs):
                name = ROMAN[i] if i < len(ROMAN) else str(i + 1)
                own = answers.get(name, "") if answers else answer
                if len(runs) > 1 and not answers and own and not any(same(a, node) for a in _answers_in(own)):
                    own = ""  # the book works out only one of them
                items.append((name if len(runs) > 1 else "", node, own))
    out = []
    for name, start, own in items:
        if not _worth_asking(start):
            continue
        trust, final = _judge(start, own)
        shown = plain(start)
        kind = kind_of(shown)
        verb = "Expand" if kind == "expand" else "Work out"
        out.append(Question(f"{ident}{f'-{name}' if name else ''}", chapter, f"{verb} {shown}", shown, kind, final,
                            raw.page, trust, skill_of(kind, shown)))  # type: ignore[arg-type]
    lost = [name for name, part in parts.items() if out and re.search(r"[\d^]", part) and name not in
            [n for n, _, _ in items]]
    out += [Question(f"{ident}-{n}", chapter, f"{intro} ({n}) {parts[n]}", answer=answers.get(n, ""), page=raw.page,
                     trust="flagged") for n in lost]
    if not out:
        out.append(Question(ident, chapter, text, answer=answer, page=raw.page, trust="discuss"))
    return out


def read_chapter(pages: list[tuple[int, list[str]]], chapter: str,
                 headings: Mapping[int, list[Heading]] | None = None, title: str = "") -> Chapter:
    """`pages` are (position in the PDF, lines)."""
    first_answers = next((i for i, (_, lines) in enumerate(pages) if any(x.startswith("Page No") for x in lines)),
                         len(pages))
    offsets = Counter(int(line) - number for number, lines in pages[:first_answers] for line in lines
                      if re.fullmatch(r"\d{1,3}", line))
    offset = offsets.most_common(1)[0][0] if offsets else 0
    reading = {number: without_noise(lines, title) for number, lines in pages[:first_answers]}
    passages = [Passage(str(number + offset), text) for number, lines in reading.items() for text in _paragraphs(lines)]
    lessons = find_lessons(headings or {}, min(reading), max(reading), offset, title, chapter) if reading else []
    questions: dict[str, Question] = {}
    for raw in split_raw([line for _, lines in pages[first_answers:] for line in lines]):
        for q in to_questions(raw, chapter):
            ident, n = q.id, 2
            while ident in questions:
                ident, n = f"{q.id}.{n}", n + 1
            questions[ident] = Question(**{**q.__dict__, "id": ident})
    return Chapter(list(questions.values()), passages, with_pages(lessons, reading, headings or {}, offset),
                   chapter, title)


def _paragraphs(lines: list[str], size: int = 90) -> list[str]:
    out: list[list[str]] = [[]]
    for line in lines:
        if len(re.findall(r"[A-Za-z]{3,}", line)) < 3:
            continue
        if sum(len(x.split()) for x in out[-1]) >= size:
            out.append([])
        out[-1].append(line)
    return [" ".join(p) for p in out if p]
