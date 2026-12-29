"""Checks written work line by line and finds the first wrong step."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import sympy as sp

from .expr import Add, Div, MathError, Mul, Neg, Node, Num, Pow, Sym, parse_line, same, symbols, to_sympy, walk
from .mistakes import Mistake, diagnose

Kind = Literal["expand", "evaluate", "solve"]
Outcome = Literal["correct", "wrong", "unfinished", "unreadable"]


@dataclass(frozen=True)
class WorkResult:
    outcome: Outcome
    line: int = -1  # 0-based: the wrong, unreadable or last line
    message: str = ""
    mistake: Mistake | None = None
    before: Node | None = None  # the last correct expression before the wrong one
    written: Node | None = None
    good_lines: list[int] = field(default_factory=list)
    part: int = 0  # which piece of a chain a = b = c is wrong
    sides: tuple[list[Node], list[Node]] | None = None  # for an equation: the right one before, and the wrong one


def is_finished(kind: Kind, node: Node) -> str:
    """'' when the answer is in its final form, else what is left to do."""
    value = to_sympy(node)
    if kind == "evaluate":
        single = isinstance(node.arg if isinstance(node, Neg) else node, Num | Div)
        return "" if single and all(isinstance(n, Num | Div | Neg) for n in walk(node)) else "work_out"
    for part in walk(node):
        if isinstance(part, Pow) and isinstance(part.base, Add | Mul | Neg):
            return "open_brackets"
        if isinstance(part, Mul) and any(isinstance(f, Add) for f in part.factors):
            return "open_brackets"
        if isinstance(part, Neg) and isinstance(part.arg, Add):
            return "open_brackets"
        if isinstance(part, Mul) and (sum(isinstance(f, Num | Div) for f in part.factors) > 1
                                      or len(set(part.factors)) < len(part.factors)):
            return "work_out"
    count = len(node.terms) if isinstance(node, Add) else 1
    return "" if count == len(sp.Add.make_args(sp.expand(value))) else "collect_terms"


def solutions(sides: list[Node]) -> Any:
    if len(sides) != 2:
        raise MathError("Write one equation on each line, such as 2x = 6.")
    letters = sorted({s for side in sides for s in symbols(side)})
    if len(letters) != 1:
        raise MathError("This equation should have exactly one letter.")
    return sp.solveset(to_sympy(sides[0]) - to_sympy(sides[1]), sp.Symbol(letters[0]), sp.S.Complexes)


def check_work(kind: Kind, start: str, lines: list[str]) -> WorkResult:
    if kind == "solve":
        return _check_equation(start, lines)
    before = parse_line(start)[0]
    good: list[int] = []
    last = before
    for i, text in enumerate(lines):
        try:
            parts = parse_line(text)
            for at, part in enumerate(parts):
                if not same(part, before):
                    return WorkResult("wrong", i, "", diagnose(last, part), last, part, good, at)
                last = part
        except MathError as error:
            return WorkResult("unreadable", i, str(error), before=last, good_lines=good)
        good.append(i)
    left = is_finished(kind, last) if good else "start"
    return WorkResult("unfinished" if left else "correct", len(lines) - 1, left, before=last, good_lines=good)


def _check_equation(start: str, lines: list[str]) -> WorkResult:
    sides = parse_line(start)
    wanted, last = solutions(sides), sides
    good: list[int] = []
    for i, text in enumerate(lines):
        try:
            sides = parse_line(text)
            found = solutions(sides)
        except MathError as error:
            return WorkResult("unreadable", i, str(error), before=last[0], good_lines=good)
        if found != wanted:
            return WorkResult("wrong", i, "", Mistake("unbalanced"), last[0], sides[0], good,
                              sides=(last, sides))
        last = sides
        good.append(i)
    alone = any(isinstance(a, Sym) and not symbols(b) for a, b in (last, last[::-1]))
    done = bool(good) and alone
    return WorkResult("correct" if done else "unfinished", len(lines) - 1, "" if done else "find_letter",
                      before=last[0], good_lines=good)
