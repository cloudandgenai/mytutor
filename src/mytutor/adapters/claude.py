"""Optional LLM engines (config: engines.tutor / engines.photo = llm). The rules still decide what is right;
the LLM words it, answers open questions and can read photos. Any failure falls back to the offline engine."""

from __future__ import annotations

import base64
import logging
import re
from typing import Any

from pydantic import BaseModel

from ..app.config import Llm
from ..app.ports import PhotoError, PhotoReader, PhotoReading, WrittenLine
from ..domain.book import Passage
from ..domain.checker import is_finished
from ..domain.expr import MathError, parse, parse_line, plain, same, symbols
from ..domain.question import Question
from ..domain.tutor import Beat, Reply, Session

log = logging.getLogger("mytutor.llm")

TUTOR_PROMPT = """You are Diya, a warm maths tutor for a Grade 8 student in India (CBSE, NCERT Ganita Prakash).
You speak aloud, so use short, natural sentences and simple words.

An algebra system has already checked the work and planned the next teaching step. You are given that plan.
Reword the plan so that it responds to what the student just said. Keep its meaning, its question and its numbers.
If the plan says it did not understand the student, answer the student briefly using the book passages, then bring
them back to the question.

Never give away the final answer or a step the plan does not give. Never contradict the plan about what is right.
Write maths in `show` between $ signs as LaTeX, and in `say` in words, as you would read it aloud.
List in `equalities` every equation you state as true, in plain form such as (a+b)^2 = a^2+2ab+b^2."""

PHOTO_PROMPT = """Copy the handwritten maths in this notebook photo, one entry per written line, top to bottom.
Copy exactly what is written, including any mistakes. Do not correct, complete or solve anything.
Use plain text maths: ^ for powers, / for fractions, brackets as written. Skip words, dates and headings.
Set sure to false for a line with any character you had to guess."""


class SpokenReply(BaseModel):
    say: str
    show: str
    equalities: list[str]


class CopiedLine(BaseModel):
    text: str
    sure: bool


class CopiedPage(BaseModel):
    lines: list[CopiedLine]


def make_client(cfg: Llm, api_key: str | None) -> Any:
    """Without a key, the SDK uses the machine's own sign-in, if there is one."""
    import anthropic

    return anthropic.Anthropic(api_key=api_key, timeout=cfg.timeout_s, max_retries=1)


def _ask(client: Any, cfg: Llm, model: str, content: Any, shape: type[BaseModel], system: str) -> Any:
    response = client.messages.parse(
        model=model,
        max_tokens=cfg.max_tokens,
        system=system,
        output_config={"effort": cfg.effort},
        messages=[{"role": "user", "content": content}],
        output_format=shape,
    )
    if response.stop_reason != "end_turn" or response.parsed_output is None:
        raise RuntimeError(f"no usable answer ({response.stop_reason})")
    return response.parsed_output


def _holds(equality: str) -> bool:
    try:
        parts = parse_line(equality)
        return all(same(parts[0], p) for p in parts[1:])
    except MathError:
        return False


def _gives_away(snippet: str, question: Question) -> bool:
    """The finished answer, when the plan did not give it."""
    try:
        parts = parse_line(snippet)
    except MathError:
        return False
    if question.kind == "solve":
        return len(parts) == 2 and any(is_finished("expand", p) == "" and not symbols(p) for p in parts)
    start = parse(question.start)
    return any(same(p, start) and not is_finished(question.kind, p) for p in parts)


def problem_with(answer: SpokenReply, plan: str, session: Session) -> str:
    """Why this wording can't be used, or empty. The algebra engine has the last word."""
    known = [plan, *session.lines]
    shown = [x for x in re.findall(r"\$([^$]+)\$", answer.show) if not any(x in k for k in known)]
    question = session.question
    if question.start and any(_gives_away(x, question) for x in [*shown, *answer.equalities]
                              if not any(x in k for k in known)):
        return "it gave the answer away"
    if question.kind != "solve":  # the two sides of an equation to solve are not identical expressions
        claims = [*answer.equalities, *(x for x in shown if "=" in x)]
        if not all(_holds(x) for x in claims if not any(x in k for k in known)):
            return "it stated something untrue"
    return ""


class ClaudeVoice:
    def __init__(self, client: Any, cfg: Llm) -> None:
        self.client, self.cfg, self.problem = client, cfg, ""

    def reword(self, session: Session, heard: str, reply: Reply, passages: list[Passage]) -> Reply | None:
        plan = "\n".join(f"- {beat.show}" for beat in reply.beats)
        book = "\n".join(f"[page {p.page}] {p.text}" for p in passages) or "(none)"
        content = (
            f"<question>{session.question.start or session.question.text}</question>\n"
            f"<student_work>{chr(10).join(session.lines) or '(nothing yet)'}</student_work>\n"
            f"<book>{book}</book>\n<understood>{reply.understood}</understood>\n"
            f"<student_said>{heard or '(showed written work)'}</student_said>\n<plan>\n{plan}\n</plan>"
        )
        try:
            answer = _ask(self.client, self.cfg, self.cfg.tutor_model, content, SpokenReply, TUTOR_PROMPT)
        except Exception as error:  # any failure must leave the lesson running
            log.warning("tutor LLM failed, using the offline wording: %s", type(error).__name__)
            self.problem = "The tutor LLM isn't answering, so Diya is using her offline wording."
            return None
        self.problem = ""
        if reason := problem_with(answer, plan, session):
            log.warning("tutor LLM reply dropped: %s", reason)
            return None
        board = [action for beat in reply.beats for action in beat.board]
        return Reply([Beat(answer.say, answer.show, board)], reply.choices, reply.understood)


class ClaudePhotoReader:
    def __init__(self, client: Any, cfg: Llm, fallback: PhotoReader) -> None:
        self.client, self.cfg, self.fallback, self.problem = client, cfg, fallback, ""

    def read(self, photo: bytes, question: Question) -> PhotoReading:
        kind = "image/png" if photo.startswith(b"\x89PNG") else "image/jpeg"
        image = {"type": "image", "source": {"type": "base64", "media_type": kind,
                                             "data": base64.b64encode(photo).decode()}}
        content = [image, {"type": "text", "text": f"The question being answered is: {question.start}"}]
        try:
            page = _ask(self.client, self.cfg, self.cfg.photo_model, content, CopiedPage, PHOTO_PROMPT)
        except Exception as error:
            log.warning("photo LLM failed, using the offline reader: %s", type(error).__name__)
            self.problem = "The photo LLM isn't answering, so the offline reader is being used."
            return self.fallback.read(photo, question)
        self.problem = ""
        if not page.lines:
            raise PhotoError("I can't see any maths in that picture. Fill the picture with your work and try again.")
        return PhotoReading([WrittenLine(*_neat(line)) for line in page.lines])


def _neat(line: CopiedLine) -> tuple[str, bool]:
    try:
        text = " = ".join(plain(p) for p in parse_line(line.text))
    except MathError:
        return line.text, False
    return (f"= {text}" if line.text.lstrip().startswith("=") else text), line.sure
