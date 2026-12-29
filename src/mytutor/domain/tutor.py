"""Diya: decides what to say, draw and ask next. Rules only; an LLM may reword her, never decide for her."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

import sympy as sp

from .checker import WorkResult, check_work, is_finished
from .correct import Correction, correct, correct_equation
from .expr import (
    Add,
    MathError,
    Mul,
    Neg,
    Node,
    Num,
    Pow,
    expanded,
    from_sympy,
    latex,
    parse,
    parse_line,
    same,
    speech,
    substitute,
    symbols,
    to_sympy,
    walk,
)
from .expr import plain as plain_text
from .mistakes import wrong_versions
from .question import Question
from .spoken import intent, to_expression
from .variants import new_numbers, open_products

Script = dict[str, Any]
Action = dict[str, Any]
LADDER = ("test_numbers", "picture", "example", "reminder", "together")
HELP_CHOICES = ["Give me a hint", "Show me a picture", "Show me an example"]


@dataclass
class Beat:
    """One thing Diya says, with what she draws while saying it."""

    say: str
    show: str
    board: list[Action] = field(default_factory=list)


@dataclass
class Expect:
    """The answer Diya is waiting for."""

    kind: Literal["maths", "truth", "ideas"]
    then: str
    answer: str = ""
    ideas: list[list[str]] = field(default_factory=list)
    tries: int = 0
    final: bool = False  # the answer must also be fully worked out


@dataclass
class Session:
    id: str
    question: Question
    stage: Literal["working", "oral", "discuss", "done"] = "working"
    lines: list[str] = field(default_factory=list)
    wrong_line: int = -1
    mistake: str = ""
    term: str = ""
    before: str = ""
    written: str = ""
    first_cause: str = ""
    helped: list[str] = field(default_factory=list)  # kinds of help already used on this step
    hints: int = 0
    attempts: int = 0
    used: set[str] = field(default_factory=set)
    expect: Expect | None = None
    oral: list[str] = field(default_factory=list)  # oral questions still to ask
    oral_asked: int = 0
    oral_right: int = 0
    gap: str = ""
    bad: str = ""
    shown: bool = False  # Diya wrote a step for the student
    counted: bool = False  # this try is in the progress record
    recorded: tuple[int, str] = (-1, "")  # the last mistake added to the record
    last: list[Beat] = field(default_factory=list)


@dataclass
class Reply:
    beats: list[Beat]
    choices: list[str] = field(default_factory=list)
    understood: bool = True  # False when Diya could not tell what the student meant


class Tutor:
    def __init__(self, script: Script, corrections: bool = True) -> None:
        self.script, self.corrections = script, corrections

    # --- wording ---------------------------------------------------------------------------------

    def _line(self, s: Session, options: Any, key: str, /, *board: Action, **values: Any) -> Beat:
        """Picks a wording not used yet and fills it in twice: once to say, once to show."""
        wordings = [options] if isinstance(options, str) else options
        fresh = [i for i in range(len(wordings)) if f"{key}:{i}" not in s.used]
        if not fresh:
            s.used -= {f"{key}:{i}" for i in range(len(wordings))}
            fresh = list(range(len(wordings)))
        s.used.add(f"{key}:{fresh[0]}")
        text = wordings[fresh[0]]

        def fill(render: Any, wrap: str) -> str:
            return str(re.sub(r"\{(\w+)\}", lambda m: (
                f"{wrap}{render(values[m[1]])}{wrap}" if isinstance(values[m[1]], Num | Add | Neg | Mul | Pow)
                or hasattr(values[m[1]], "name") or hasattr(values[m[1]], "top") else str(values[m[1]])), text))

        say = re.sub(r",\s*([.,?!])", r"\1", fill(speech, ""))
        return Beat(say, fill(latex, "$"), list(board))

    def phrase(self, s: Session, key: str, /, *board: Action, **values: Any) -> Beat:
        return self._line(s, self.script[key], key, *board, **values)

    def _cause(self, mistake: str) -> str:
        return str(self.script["mistakes"][mistake]["cause"])

    def _reply(self, s: Session, beats: list[Beat], choices: list[str] | None = None) -> Reply:
        s.last = beats
        return Reply(beats, choices or [])

    # --- starting --------------------------------------------------------------------------------

    def greet(self, s: Session, past_mistake: str = "") -> Reply:
        if not s.question.start:
            s.stage = "discuss"
            return self._reply(s, [self.phrase(s, "greet_discuss")])
        sides = parse_line(s.question.start)
        write = _write(" = ".join(latex(p) for p in sides))
        if len(sides) == 2:
            text = f"{speech(sides[0])} equals {speech(sides[1])}"
            beat = self.phrase(s, "greet", write, start=text)
            beat.show = beat.show.replace(text, f"${latex(sides[0])} = {latex(sides[1])}$")
        else:
            beat = self.phrase(s, "greet", write, start=sides[0])
        beats = [beat]
        if past_mistake in self.script["mistakes"]:
            beats.append(self.phrase(s, "remember", cause=self._cause(past_mistake)))
        return self._reply(s, beats, ["I don't know how to start"])

    # --- written work ----------------------------------------------------------------------------

    def look_at(self, s: Session, lines: list[str]) -> Reply:
        """Checks the written lines and responds to the first thing that matters."""
        q, s.lines, s.expect = s.question, lines, None
        s.attempts += 1
        result = check_work(q.kind, q.start, lines)
        if result.outcome == "wrong":
            return self._wrong(s, result)
        s.wrong_line, s.mistake, s.helped = -1, "", []
        s.before = plain_text(result.before) if result.before else ""
        board = [_mark(i, "good") for i in result.good_lines]
        if result.outcome == "unreadable":
            beat = self.phrase(s, "unreadable", *board, _mark(result.line, "hint"), line=result.line + 1,
                                reason=result.message)
            return self._reply(s, [beat])
        if result.outcome == "unfinished":
            beat = self._line(s, self.script["unfinished"][result.message], f"unfinished.{result.message}", *board)
            return self._reply(s, [beat], ["Give me a hint"])
        s.stage = "oral"
        s.oral = self._oral_plan(s)
        return self._reply(s, [self.phrase(s, "correct" if s.oral else "correct_short", *board), *self._next_oral(s)])

    def _wrong(self, s: Session, result: WorkResult) -> Reply:
        assert result.mistake and result.before and result.written
        before, written = plain_text(result.before), plain_text(result.written)
        if (before, written) != (s.before, s.written):
            s.helped = []
        s.wrong_line, s.mistake, s.before, s.written = result.line, result.mistake.id, before, written
        s.term = plain_text(result.mistake.term) if result.mistake.term else ""
        s.first_cause = s.first_cause or s.mistake
        s.hints += 1
        good = [_mark(i, "good") for i in result.good_lines]
        where = self.phrase(s, "wrong" if result.line else "wrong_first", *good, _mark(result.line, "bad"),
                             line=result.line + 1, good=result.line)
        if not self.corrections:
            return self._reply(s, [where, self._nudge(s)], HELP_CHOICES)
        fix = correct_equation(*result.sides) if result.sides else correct(result.before, result.written, result.part)
        why = self.phrase(s, "fix_why", why=self.script["mistakes"][s.mistake]["why"])
        return self._reply(s, [where, self._correction(s, result.line, fix), why], HELP_CHOICES)

    def _correction(self, s: Session, line: int, fix: Correction) -> Beat:
        """Says what the line should be while the editor underlines what is wrong."""
        board = {"type": "correct", "line": line, "part": fix.part, "equation": len(fix.fixed) > 1,
                 "fixed": _chain_latex(fix.fixed),
                 "right": [ok for _, ok in fix.terms]}
        if len(fix.fixed) > 1:
            text = _chain_speech(fix.fixed)
            beat = self.phrase(s, "fix_line", board, fixed=text)
            beat.show = beat.show.replace(text, f"${_chain_latex(fix.fixed)}$")
            return beat
        name = {(True, True): "fix_changed", (False, True): "fix_missing", (True, False): "fix_extra"}.get(
            (fix.wrong is not None, fix.right is not None), "fix_line")
        return self.phrase(s, name, board, wrong=fix.wrong, right=fix.right, fixed=fix.fixed[0])

    def _nudge(self, s: Session) -> Beat:
        term = parse(s.term) if s.term else "that term"
        return self._line(s, self.script["mistakes"][s.mistake]["nudge"], f"nudge.{s.mistake}", term=term)

    # --- help ------------------------------------------------------------------------------------

    def help(self, s: Session, wanted: str = "") -> Reply:
        """The next kind of help. Each kind is used once per mistake, from a light touch to solving together."""
        s.expect = None
        s.hints += 1
        if s.question.kind == "solve":
            order: tuple[str, ...] = ("example", "reminder", "together")
        elif s.wrong_line >= 0:
            order = LADDER if symbols(self._current(s)) else ("reminder", "example", "together")
        else:
            order = ("first_step", "example", "together") if not s.lines else ("example", "together")
        options = ([wanted] if wanted in order or wanted == "picture" else []) + [m for m in order if m not in s.helped]
        for move in [*options, "together"]:
            reply: Reply | None = getattr(self, f"_help_{move}")(s)
            if reply:
                s.helped.append(move)
                return reply
        raise AssertionError("solving together always works")  # pragma: no cover

    def _current(self, s: Session) -> Node:
        return parse(s.before) if s.before else parse(s.question.start)

    def _help_first_step(self, s: Session) -> Reply:
        beat = self._line(s, self.script["first_step"][s.question.skill], "first_step", start=self._current(s))
        return self._reply(s, [beat], ["Show me an example"])

    def _help_test_numbers(self, s: Session) -> Reply | None:
        before, written = self._current(s), parse(s.written)
        letters = sorted({*symbols(before), *symbols(written)})
        for shift in range(4):
            values = {name: str(2 + i + shift) for i, name in enumerate(letters)}
            good, bad = (sp.nsimplify(to_sympy(substitute(n, values))) for n in (before, written))
            if good != bad and good.is_number and bad.is_number:
                break
        else:
            return None
        pairs = [f"{name} = {value}" for name, value in values.items()]
        beat = self.phrase(s, "test_numbers", _write(latex(before)), _write(", ".join(pairs), "hint"),
                            values=" and ".join(pairs), before=before)
        beat.say = beat.say.replace(" = ", " equals ")
        s.gap = plain_text(from_sympy(abs(good - bad)))
        s.expect = Expect("maths", "tested", plain_text(from_sympy(good)))
        s.bad = plain_text(from_sympy(bad))
        return self._reply(s, [beat], ["Show me a picture"])

    def _help_picture(self, s: Session) -> Reply | None:
        if s.question.kind == "solve":
            return None
        box = find_box(self._current(s))
        if box is None:
            return None
        rows, columns = box
        shaded = _shaded(s.mistake, len(rows), len(columns))
        total = expanded(Add(tuple(Mul((rows[r], columns[c])) for r, c in shaded)))
        cells = [["?" if (r, c) in shaded else latex(expanded(Mul((row, col)))) for c, col in enumerate(columns)]
                 for r, row in enumerate(rows)]
        board = {"type": "area", "rows": [latex(r) for r in rows], "columns": [latex(c) for c in columns],
                 "cells": cells, "shaded": [list(p) for p in shaded]}
        beat = self.phrase(s, "picture" if len(shaded) > 1 else "picture_cell", board)
        s.expect = Expect("maths", "pictured", plain_text(total))
        return self._reply(s, [beat])

    def _help_example(self, s: Session, opening: str = "example_intro") -> Reply:
        example = self.script["examples"][s.question.skill]
        problem = parse_line(example["problem"])
        intro = self.phrase(s, opening, {"type": "clear"}, _write(_chain_latex(problem)),
                             problem=problem[0] if len(problem) == 1 else _chain_speech(problem))
        if len(problem) == 2:
            intro.show = intro.show.replace(_chain_speech(problem), f"${_chain_latex(problem)}$")
        beats = [intro]
        for step in example["steps"]:
            parts = parse_line(step)
            shown = _chain_latex(parts)
            beats.append(Beat(_chain_speech(parts) + ".", f"${shown}$", [_write(shown)]))
        return self._reply(s, [*beats, self.phrase(s, "example_end")])

    def teach(self, s: Session) -> Reply:
        """A worked example for a lesson, before any question is tried."""
        reply = self._help_example(s, "lesson_intro")
        return Reply([*reply.beats[:-1], self.phrase(s, "lesson_end")])

    def _help_reminder(self, s: Session) -> Reply:
        mistake = s.mistake or "unbalanced"
        return self._reply(s, [self.phrase(s, "reminder", why=self.script["mistakes"][mistake]["why"])])

    def _help_together(self, s: Session) -> Reply:
        s.shown = True
        if s.question.kind == "solve":
            left, right = parse_line(s.question.start)
            root = sp.solve(to_sympy(left) - to_sympy(right))[0]
            letter = symbols(Add((left, right)))[0]
            answer = f"{letter} = {sp.sstr(root)}"
            beat = self.phrase(s, "together_last", _write(answer), next=answer)
            beat.say = beat.say.replace(" = ", " equals ")
            return self._reply(s, [beat])
        before = self._current(s)
        step = open_products(before)
        following = step if step is not None and is_finished("expand", before) != "" else None
        if following is not None and symbols(before):
            s.before = plain_text(following)  # asked again, she goes on from here
            return self._reply(s, [self.phrase(s, "together", _write(latex(before)), _write("= " + latex(following)),
                                                before=before, next=following)])
        final = expanded(before)
        return self._reply(s, [self.phrase(s, "together_last", _write(latex(before)), _write("= " + latex(final)),
                                            next=final)])

    def _letters(self, s: Session) -> set[str]:
        known = [s.question.start, s.expect.answer if s.expect else ""]
        return {c for text in known for c in text if c.isalpha()}

    # --- talking ---------------------------------------------------------------------------------

    def hear(self, s: Session, text: str) -> Reply:
        """Responds to what the student said or typed in the chat."""
        meaning, maths = intent(text), to_expression(text, self._letters(s))
        if meaning == "repeat" and s.last:
            return Reply(s.last)
        if s.stage == "done":
            return self._reply(s, [self.phrase(s, "done")])
        if s.stage == "discuss":
            return self._discuss(s)
        if s.expect and (reply := self._answer(s, text, meaning, maths)):
            return reply
        if s.stage == "oral":
            return self._oral_missed(s) if meaning in ("stuck", "simpler", "together", "why", "example", "picture") \
                else self._lost(s)
        if meaning in ("picture", "example", "together"):
            return self.help(s, meaning)
        if meaning in ("why", "simpler") and s.mistake:
            return self.help(s, "reminder")
        if meaning in ("stuck", "why", "simpler"):
            return self.help(s)
        if maths is not None or "=" in text:
            return self._spoken_step(s, text, maths)
        return self._lost(s)

    def _lost(self, s: Session) -> Reply:
        reply = self._reply(s, [self.phrase(s, "lost")], HELP_CHOICES)
        reply.understood = False
        return reply

    def _spoken_step(self, s: Session, text: str, maths: Node | None) -> Reply:
        """A step said aloud is treated like a written line: it replaces the wrong one or is added."""
        try:
            line = _chain_plain(parse_line(text))
        except MathError:
            if maths is None or s.question.kind == "solve":
                return self._lost(s)
            line = plain_text(maths)
        kept = s.lines[: s.wrong_line] if s.wrong_line >= 0 else s.lines
        repaired = s.wrong_line >= 0
        reply = self.look_at(s, [*kept, line])
        reply.beats[0].board.insert(0, {"type": "lines", "lines": list(s.lines)})
        if repaired and s.wrong_line < 0 and s.stage == "working":
            reply.beats.insert(0, self.phrase(s, "fixed"))
        return reply

    def _answer(self, s: Session, text: str, meaning: str, maths: Node | None) -> Reply | None:
        """Judges a reply to Diya's question; None when it isn't an answer to it."""
        expect = s.expect
        assert expect
        if expect.kind == "truth":
            low = text.lower().replace("’", "'")
            right = bool(re.search(r"\b(no|nope|not|wrong|incorrect|false|mistake|different)\b|n't\b", low))
            if not right and not re.search(r"\b(yes|yeah|right|correct|true|same|okay|ok)\b", low):
                return None
        elif expect.kind == "ideas":
            words = set(re.findall(r"[a-z0-9]+", text.lower()))
            if meaning in ("stuck", "repeat") or len(words) < 1:
                return None
            right = any(all(any(w.startswith(idea) for w in words) for idea in group) for group in expect.ideas)
        else:
            if maths is None:
                return None
            wanted = parse(expect.answer)
            right = same(maths, wanted) and not (expect.final and is_finished(s.question.kind, maths))
            if expect.then == "round_number":
                right = right and isinstance(maths, Add)
        if not right and expect.tries == 0 and expect.kind != "truth":
            expect.tries = 1
            return self._reply(s, [self.phrase(s, "not_quite")], ["Tell me the answer"] if s.stage == "oral" else [])
        s.expect = None
        return self._after_answer(s, expect, right)

    def _after_answer(self, s: Session, expect: Expect, right: bool) -> Reply:
        lead = self.phrase(s, "praise") if right else self._tell(s, expect)
        if expect.then == "tested":
            bad = parse(s.bad)
            result = self.phrase(s, "test_result", _write(f"{expect.answer} \\ne {latex(bad)}", "bad"),
                                  good=parse(expect.answer), bad=bad, gap=parse(s.gap))
            return self._reply(s, [result] if right else [lead, result], ["Show me a picture", "Show me an example"])
        if expect.then == "pictured":
            answer = parse(expect.answer)
            return self._reply(s, [*([] if right else [lead]), self.phrase(
                s, "picture_right", _write(latex(answer), "good"), answer=answer)])
        s.oral_right += right
        return self._reply(s, [lead, *self._next_oral(s)])

    def _tell(self, s: Session, expect: Expect) -> Beat:
        if expect.kind == "maths":
            return self.phrase(s, "tell", answer=parse(expect.answer))
        return self.phrase(s, "spot_answer", cause=self._cause(self._spot(s)[0]))

    # --- oral check ------------------------------------------------------------------------------

    def _spot(self, s: Session) -> tuple[str, Node]:
        """A typical wrong answer to this same question."""
        return wrong_versions(parse(s.question.start))[0]

    def _oral_plan(self, s: Session) -> list[str]:
        if s.question.kind == "solve":
            return []
        start = parse(s.question.start)
        first = "predict" if symbols(start) else "round_number"
        has_wrong = bool(wrong_versions(start))
        return [first, *(["spot", "spot_why"] if has_wrong else []), "transfer"]

    def _next_oral(self, s: Session) -> list[Beat]:
        if not s.oral:
            return self._finish(s)
        name = s.oral.pop(0)
        s.oral_asked += 1
        start, words = parse(s.question.start), self.script["oral"]
        if name == "predict":
            letter = symbols(start)[-1]
            s.expect = Expect("maths", name, plain_text(expanded(substitute(start, {letter: "0"}))))
            return [self._line(s, words[name], name, letter=parse(letter))]
        if name == "round_number":
            number = min((n for n in walk(start) if isinstance(n, Num)), key=_far_from_round)
            s.expect = Expect("maths", name, number.text)
            return [self._line(s, words[name], name, number=number)]
        if name == "transfer":
            fresh = new_numbers(start, len(s.id) + s.attempts)
            s.expect = Expect("maths", name, plain_text(expanded(fresh)), final=True)
            return [self._line(s, words[name], name, _write(latex(fresh)), start=fresh)]
        cause, wrong = self._spot(s)
        if name == "spot":
            s.expect = Expect("truth", name)
            return [self._line(s, words[name], name, _write(latex(wrong), "hint"), wrong=wrong)]
        s.expect = Expect("ideas", name, ideas=[[str(w) for w in g] for g in self.script["mistakes"][cause]["ideas"]])
        return [self._line(s, words[name], name)]

    def _oral_missed(self, s: Session) -> Reply:
        expect, s.expect = s.expect, None
        assert expect
        return self._after_answer(s, expect, False)

    def _finish(self, s: Session) -> list[Beat]:
        s.stage = "done"
        beats = []
        if s.first_cause and not s.shown:
            beats.append(self.phrase(s, "summary_journey", cause=self._cause(s.first_cause)))
        if s.oral_asked:
            beats.append(self.phrase(s, "summary_understood" if explained(s) else "summary_practice"))
        return beats

    def _discuss(self, s: Session) -> Reply:
        s.stage = "done"
        if not s.question.answer:
            return self._reply(s, [self.phrase(s, "no_book_answer")])
        beat = self.phrase(s, "discuss_answer", {"type": "note", "text": s.question.answer})
        return self._reply(s, [beat])


def explained(s: Session) -> bool:
    return s.oral_asked > 0 and s.oral_right * 3 >= s.oral_asked * 2


def _far_from_round(number: Num) -> tuple[float, float]:
    """11 is close to 10 and 999 to 1000, so those are the ones worth splitting."""
    value = float(number.text)
    size = 10.0 ** (len(str(int(value))) - 1)
    return abs(value - round(value / size) * size), -value


def find_box(node: Node) -> tuple[tuple[Node, ...], tuple[Node, ...]] | None:
    """The sides of an area picture for the first product of brackets in the expression."""
    for part in walk(node):
        if isinstance(part, Pow) and isinstance(part.base, Add) and part.exp == Num("2"):
            return part.base.terms, part.base.terms
        if isinstance(part, Mul):
            groups = [f for f in part.factors if isinstance(f, Add)]
            others = tuple(f for f in part.factors if not isinstance(f, Add))
            if len(groups) == 2 and not others:
                return groups[0].terms, groups[1].terms
            if len(groups) == 1 and others:
                return (others[0] if len(others) == 1 else Mul(others),), groups[0].terms
    return None


def _shaded(mistake: str, rows: int, columns: int) -> list[tuple[int, int]]:
    cells = [(r, c) for r in range(rows) for c in range(columns)]
    if mistake in ("square_each_part", "middle_not_doubled", "middle_sign", "first_and_last_only"):
        return [(r, c) for r, c in cells if r != c]
    if mistake in ("first_term_only", "minus_not_shared"):
        return [(r, c) for r, c in cells if c > 0]
    return [cells[-1]]


def _write(text: str, tone: str = "plain") -> Action:
    return {"type": "write", "latex": text, "tone": tone}


def _mark(line: int, tone: str) -> Action:
    return {"type": "mark", "line": line, "tone": tone}


def _chain_latex(parts: list[Node]) -> str:
    return " = ".join(latex(p) for p in parts)


def _chain_plain(parts: list[Node]) -> str:
    return " = ".join(plain_text(p) for p in parts)


def _chain_speech(parts: list[Node]) -> str:
    return " equals ".join(speech(p) for p in parts).rstrip(",")
