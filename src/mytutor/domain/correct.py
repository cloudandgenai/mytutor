"""What a wrong line should have been, and which of its terms are wrong. Every suggestion equals the line before."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import sympy as sp

from .checker import is_finished, solutions
from .expr import Add, Neg, Node, expanded, from_sympy, latex, same, symbols, to_sympy
from .variants import open_products


@dataclass(frozen=True)
class Correction:
    part: int  # which piece of a chain a = b = c; for an equation, which side; -1 is the whole line
    terms: list[tuple[str, bool]]  # each written term, ready to show, and whether it is right
    fixed: list[Node]  # the corrected piece, or both sides of an equation
    wrong: Node | None = None  # the only wrong term and what it should be, when there is just one
    right: Node | None = None


def terms_of(node: Node) -> tuple[Node, ...]:
    return node.terms if isinstance(node, Add) else (node,)


def _flat(node: Node) -> Node:
    """a + (b + c) -> a + b + c, with each term worked out."""
    out: list[Node] = []
    for term in terms_of(node):
        inner = _flat(term) if isinstance(term, Add) else expanded(term)
        out += terms_of(inner)
    return Add(tuple(out)) if len(out) > 1 else out[0]


def _forms(before: Node) -> list[Node]:
    """Correct ways to write the next line, from fully worked out to one small step."""
    steps: list[Node] = [before]
    while len(steps) < 6 and (following := open_products(steps[-1])) is not None:
        steps.append(following)
    return [expanded(before), _flat(steps[-1]), *(_flat(s) for s in steps[:-1]), *steps[1:]]


def _pairs(written: tuple[Node, ...], wanted: tuple[Node, ...]) -> tuple[list[int], list[int]]:
    """Positions left over on each side after matching equal terms."""
    free = list(range(len(wanted)))
    lost = []
    for i, term in enumerate(written):
        match = next((j for j in free if same(term, wanted[j])), None)
        if match is None:
            lost.append(i)
        else:
            free.remove(match)
    return lost, free


def correct(before: Node, written: Node, part: int = 0) -> Correction:
    mine = terms_of(written)
    forms = _forms(before)
    scored = [(form, *_pairs(mine, terms_of(form))) for form in forms]
    form, lost, free = max(scored, key=lambda s: (len(mine) - len(s[1]), -len(s[2])))
    if len(lost) * 2 > len(mine):  # mostly wrong: show the line that is as far along as theirs
        lost, free = list(range(len(mine))), []
        step = open_products(before)
        form = step if step is not None and is_finished("expand", written) else forms[0]
    terms = [(_signed(t, i), i not in lost) for i, t in enumerate(mine)]
    if len(lost) <= 1 and len(free) <= 1 and len(lost) < len(mine):
        wanted = terms_of(form)
        return Correction(part, terms, [form], mine[lost[0]] if lost else None, wanted[free[0]] if free else None)
    return Correction(part, terms, [form])


def _signed(term: Node, i: int) -> str:
    return latex(term) if i == 0 or isinstance(term, Neg) else f"+{latex(term)}"


def correct_equation(before: list[Node], written: list[Node]) -> Correction:
    """Keeps the side the student wrote and mends the other one; otherwise gives the solved line."""
    root = next(iter(solutions(before)))
    letter = sp.Symbol(symbols(Add(tuple(before)))[0])
    shown = [(latex(side), False) for side in written]
    for kept, mended in ((0, 1), (1, 0)):
        if symbols(written[mended]) or not symbols(written[kept]):
            continue
        value: Any = to_sympy(written[kept]).subs(letter, root)
        if value.is_finite:
            sides = list(written)
            sides[mended] = from_sympy(value)
            return Correction(mended, [(t, i == kept) for i, (t, _) in enumerate(shown)], sides)
    return Correction(-1, shown, [from_sympy(letter), from_sympy(root)])

