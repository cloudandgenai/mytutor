from pathlib import Path

import pytest
import yaml

from mytutor.domain.question import Question, kind_of, skill_of
from mytutor.domain.tutor import Session, Tutor

ROOT = Path(__file__).resolve().parents[1]


def ask(start: str, **more: str) -> Question:
    if not start:
        return Question("q", "6", "Explain why", trust="discuss", **more)
    kind = kind_of(start)
    return Question("q", "6", f"Do {start}", start, kind, skill=skill_of(kind, start), **more)


@pytest.fixture(scope="session")
def script():
    return yaml.safe_load((ROOT / "content" / "tutor.yaml").read_text(encoding="utf-8"))


@pytest.fixture
def tutor(script):
    return Tutor(script)


@pytest.fixture
def lesson(tutor):
    def begin(start: str, **more: str):
        session = Session("s1", ask(start, **more))
        tutor.greet(session)
        return session

    return begin


def said(reply) -> str:
    return " ".join(b.say for b in reply.beats)


def shown(reply) -> str:
    return " ".join(b.show for b in reply.beats)


def drawn(reply, kind: str) -> list:
    return [a for b in reply.beats for a in b.board if a["type"] == kind]
