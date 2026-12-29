"""A question, the skill it practises, and what is recorded about it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .checker import Kind
from .expr import Add, Mul, Neg, Node, Num, Pow, parse, parse_line, plain, symbols, walk

Trust = Literal["verified", "computed", "flagged", "discuss", "practice"]
Status = Literal["new", "needs_help", "with_help", "alone", "understood", "mastered"]


@dataclass(frozen=True)
class Question:
    id: str
    chapter: str
    text: str
    start: str = ""  # the expression or equation to work on; empty for open-ended questions
    kind: Kind = "expand"
    answer: str = ""
    page: str = ""
    trust: Trust = "practice"
    skill: str = "other"


def _opposite(left: Node, right: Node) -> bool:
    if not (isinstance(left, Add) and isinstance(right, Add) and len(left.terms) == len(right.terms) == 2):
        return False
    flip = right.terms[1].arg if isinstance(right.terms[1], Neg) else Neg(right.terms[1])
    return left.terms[0] == right.terms[0] and left.terms[1] == flip


def _number_skill(node: Node) -> str:
    """Which shortcut suits the numbers: 98 × 102 sits around 100, 3279 × 11 splits, 103^2 is a square."""
    if isinstance(node, Pow):
        return "number_square"
    if isinstance(node, Mul) and len(node.factors) == 2 and all(isinstance(f, Num) for f in node.factors):
        a, b = (float(plain(f)) for f in node.factors)
        if a != b and (a + b) % 20 == 0 and abs(a - b) <= 20:
            return "number_tricks"
    return "number_split"


def skill_of(kind: Kind, start: str) -> str:
    if kind == "solve":
        return "equations"
    node = parse(start)
    if not symbols(node):
        return _number_skill(node)
    for part in walk(node):
        if isinstance(part, Pow) and isinstance(part.base, Add) and part.exp == Num("2"):
            minus = isinstance(part.base.terms[-1], Neg)
            return "square_difference" if minus else "square_sum"
        if isinstance(part, Mul):
            groups = [f for f in part.factors if isinstance(f, Add)]
            if len(groups) >= 2:
                return "difference_of_squares" if _opposite(groups[0], groups[1]) else "product_of_sums"
            if groups:
                return "distribute"
    return "powers"


def kind_of(start: str) -> Kind:
    parts = parse_line(start)
    if len(parts) == 2:
        return "solve"
    return "expand" if symbols(parts[0]) else "evaluate"
