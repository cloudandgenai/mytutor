"""What a finished or unfinished try says about the student's understanding of a question."""

from __future__ import annotations

from .question import Status
from .tutor import Session, explained

ORDER: list[Status] = ["new", "needs_help", "with_help", "alone", "understood", "mastered"]


def status_now(s: Session) -> Status:
    if s.stage == "done" and s.question.start:
        if explained(s) and not s.shown:
            return "understood"
        return "with_help" if s.hints or s.shown else "alone"
    if s.stage == "oral":
        return "with_help" if s.hints or s.shown else "alone"
    return "needs_help" if s.attempts or s.hints else "new"


def combine(old: Status, now: Status, understood_on: str, today: str) -> Status:
    """Never drops below the best so far; understanding shown again on a later day is mastery."""
    if now == "understood" and understood_on and understood_on < today:
        return "mastered"
    return max(old, now, key=ORDER.index)
