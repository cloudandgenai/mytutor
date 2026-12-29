"""Answers what a student asks while reading a lesson: from algebra, the lesson's idea, or the book's own sentences."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .expr import MathError, Node, expanded, parse, plain, same, substitute, symbols
from .lessons import Lesson
from .question import Question, skill_of
from .read_aloud import aloud, printed
from .search import scores, words
from .spoken import intent, to_expression
from .tutor import Beat, Reply, Session, Tutor

OPERATION = re.compile(r"[-+*/×÷^²³]|\b(plus|minus|times|squared?|cubed?|divided|into|multiplied|over|power)\b",
                       re.I)
DEFINES = re.compile(r"\b(called|known as|means?|defined?)\b", re.I)
SMALL_TALK = set(words(
    "mean meaning explain understand understood please help stuck know hint simple simpler easier again who when many "
    "much sentence line lesson chapter summary diya could would should word stand confused sure idea don get read they "
    "them there here then than have has did was want need give now not one some"))
CHOICES = ["I don't understand this", "Give me an example", "What is this page about?"]
VALUES = ("2", "3", "5", "7")


@dataclass(frozen=True)
class Place:
    """Where the student is: a page of a lesson, and the sentence last read (-1 for none)."""

    lesson: Lesson
    position: int
    sentence: int = -1


class Guide:
    def __init__(self, tutor: Tutor) -> None:
        self.tutor = tutor

    def answer(self, text: str, place: Place, lessons: list[Lesson], questions: list[Question],
               typical: Question | None) -> Reply:
        s = Session("", typical or Question("", "", ""))
        meaning = intent(text)
        try:
            beats = self._maths(s, text, questions) if OPERATION.search(text) else []
        except MathError:  # such as dividing by zero
            beats = []
        if beats:
            return Reply(beats, CHOICES[1:])
        if meaning == "example" and typical:
            beats = [Beat(b.say, b.show) for b in self.tutor.teach(s).beats]
            return Reply(beats, [CHOICES[0]])
        if topic := [w for w in words(text) if w not in SMALL_TALK]:
            if beats := self._from_book(s, text, topic, place, lessons) or self._idea_about(s, topic, typical):
                return Reply(beats, CHOICES[:2])
        elif meaning == "book" or re.search(r"\babout\b", text, re.I):
            return Reply(self._about(s, place), CHOICES[:2])
        elif beats := self._again(s, place, typical):
            return Reply(beats, CHOICES[1:])
        return Reply([self.tutor.phrase(s, "page_lost")], CHOICES, understood=False)

    # --- maths in the question ---------------------------------------------------------------------

    def _maths(self, s: Session, text: str, questions: list[Question]) -> list[Beat]:
        sides = [to_expression(x, set("abxy")) for x in re.split(r"=|\bequals?(?: to)?\b", text)]
        if len(sides) == 2 and sides[0] and sides[1]:
            return self._compare(s, sides[0], sides[1])
        node = next((x for x in sides if x), None)
        if node is None:
            return []
        worked = expanded(node)
        if plain(worked) == plain(node):
            return []
        asked = next((q for q in questions if q.start and q.kind != "solve" and same(parse(q.start), node)), None)
        idea = self._idea(s, skill_of("expand", plain(node)))
        if asked:
            return [idea, self.tutor.phrase(s, "page_question", start=parse(asked.start))]
        return [self.tutor.phrase(s, "page_worked", start=node, answer=worked), idea]

    def _compare(self, s: Session, left: Node, right: Node) -> list[Beat]:
        letters = sorted({*symbols(left), *symbols(right)})
        if same(left, right):
            if letters:
                return [self.tutor.phrase(s, "page_equal", left=left, right=right)]
            return [self.tutor.phrase(s, "page_equal_numbers", value=expanded(left))]
        if letters and not (symbols(left) and symbols(right)):
            return [self.tutor.phrase(s, "page_equation", letter=letters[0]), self._idea(s, "equations")]
        tries = [{x: VALUES[(i + shift) % len(VALUES)] for i, x in enumerate(letters)} for shift in range(len(VALUES))]
        found = [(v, expanded(substitute(left, v)), expanded(substitute(right, v))) for v in tries]
        # some values may happen to fit; other ones show the difference
        values, one, two = next((x for x in found if not same(x[1], x[2])), found[0])
        given = " and ".join(f"{k} = {v}" for k, v in values.items())
        key = "page_unequal" if letters else "page_unequal_numbers"
        return [self.tutor.phrase(s, key, values=given, left=left, right=right, one=one, two=two)]

    # --- the book ----------------------------------------------------------------------------------

    def _from_book(self, s: Session, text: str, topic: list[str], place: Place, lessons: list[Lesson]) -> list[Beat]:
        found = [(x.id, p, i) for x in lessons for p in x.pages for i in range(len(p.sentences))]
        points = scores([p.sentences[i] for _, p, i in found], " ".join(topic))
        wanted = set(topic)
        define = re.search(r"\b(what|mean|meaning|define)\b", text, re.I)
        best, top = None, 0.0
        for (lesson, page, i), score in zip(found, points, strict=True):
            if len(wanted & set(words(page.sentences[i]))) * 2 < len(wanted):
                continue  # one shared word out of many says little
            near = 1.5 if page.position == place.position else 1.2 if lesson == place.lesson.id else 1
            score *= near * (1.6 if define and DEFINES.search(page.sentences[i]) else 1)
            if score > top:
                best, top = (page, i), score
        if best is None:
            return []
        page, i = best
        key = "page_here" if page.position == place.position else "book"
        return [self.tutor.phrase(s, key, page=page.page), *_read(page.sentences[i : i + 2])]

    def _idea(self, s: Session, skill: str) -> Beat:
        return self.tutor.phrase(s, "page_idea", idea=self.tutor.script["lesson_ideas"][skill])

    def _idea_about(self, s: Session, topic: list[str], typical: Question | None) -> list[Beat]:
        idea = self._idea(s, typical.skill) if typical else None
        return [idea] if idea and set(topic) & set(words(idea.say)) - set(words("here is the main idea")) else []

    def _about(self, s: Session, place: Place) -> list[Beat]:
        topics = " It covers: " + "; ".join(place.lesson.topics) + "." if place.lesson.topics else ""
        beat = self.tutor.phrase(s, "page_about", title=place.lesson.title, topics=topics)
        return [beat, *_read(self._sentences(place)[:2])]

    def _again(self, s: Session, place: Place, typical: Question | None) -> list[Beat]:
        """'I don't understand this': the sentence once more, then the idea behind the lesson."""
        sentences = self._sentences(place)
        beats = _read(sentences[place.sentence : place.sentence + 1]) if place.sentence >= 0 else []
        if beats:
            beats.insert(0, self.tutor.phrase(s, "page_again"))
        if typical:
            beats.append(self._idea(s, typical.skill))
        return [*beats, self.tutor.phrase(s, "page_which")] if beats else []

    def _sentences(self, place: Place) -> list[str]:
        return next((p.sentences for p in place.lesson.pages if p.position == place.position), [])


def _read(sentences: list[str]) -> list[Beat]:
    return [Beat(aloud(x), printed(x)) for x in sentences]
