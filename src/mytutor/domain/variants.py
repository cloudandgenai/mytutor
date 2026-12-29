"""Makes different answers to one question: correct, wrong and unfinished; and new questions of the same shape."""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Literal

from .expr import Add, Mul, Neg, Node, Num, Pow, Sym, expanded, from_sympy, rebuild, same, to_sympy
from .expr import children as kids_of
from .mistakes import wrong_versions

Label = Literal["correct", "method", "mistake", "slip", "unfinished"]


@dataclass(frozen=True)
class Variant:
    label: Label
    lines: list[Node]
    cause: str = ""


def open_products(node: Node) -> Node | None:
    """One honest step: (a+b)^2 -> (a+b)(a+b); (a+b)(c+d) -> a(c+d) + b(c+d); k(a+b) -> ka + kb."""
    if isinstance(node, Pow) and isinstance(node.base, Add) and node.exp == Num("2"):
        return Mul((node.base, node.base))
    if isinstance(node, Mul):
        for i, factor in enumerate(node.factors):
            if isinstance(factor, Add):
                rest = (*node.factors[:i], *node.factors[i + 1 :])
                return Add(tuple(
                    Neg(Mul((*rest, t.arg))) if isinstance(t, Neg) else Mul((*rest, t)) for t in factor.terms))
    kids = kids_of(node)
    for i, kid in enumerate(kids):
        if (opened := open_products(kid)) is not None:
            return rebuild(node, (*kids[:i], opened, *kids[i + 1 :]))
    return None


def shuffled(node: Node, rng: random.Random) -> Node:
    if isinstance(node, Add):
        return Add(tuple(rng.sample(node.terms, len(node.terms))))
    if isinstance(node, Mul):
        return Mul(tuple(rng.sample(node.factors, len(node.factors))))
    return node


def make_answers(start: Node, count: int = 50, seed: int = 0) -> list[Variant]:
    """About 40% correct in different forms, 40% wrong, the rest unfinished."""
    rng = random.Random(seed)
    final = expanded(start)
    steps: list[Node] = []
    step = open_products(start)
    while step is not None and len(steps) < 4:
        steps.append(step)
        step = open_products(step)
    out = [Variant("correct", [final]), Variant("method", [*steps, final])]
    mistakes = [Variant("mistake", [wrong], name) for name, wrong in wrong_versions(start)]
    terms = final.terms if isinstance(final, Add) else (final,)
    while len(out) + len(mistakes) < count:
        turn = len(out) % 5
        if turn in (0, 1):
            out.append(Variant("correct", [shuffled(final, rng)]))
        elif turn == 2 and steps:
            out.append(Variant("unfinished", [shuffled(rng.choice(steps), rng)]))
        elif turn == 3 and steps:
            shown = rng.sample(range(len(steps)), rng.randint(1, len(steps)))
            out.append(Variant("method", [*(steps[i] for i in sorted(shown)), shuffled(final, rng)]))
        else:
            i = rng.randrange(len(terms))
            value = to_sympy(terms[i])
            bad = rng.choice([-value, value * 2, value + (1 if value.is_number else value * 2)])
            good_steps: list[Node] = steps[: rng.randint(0, len(steps))]
            wrong = from_sympy(sum(to_sympy(t) for j, t in enumerate(terms) if j != i) + bad)
            out.append(Variant("slip", [*good_steps, wrong]))
    return [*out, *mistakes][:max(count, len(out) + len(mistakes))]


def new_numbers(node: Node, seed: int) -> Node:
    """The same shape with other numbers, so it is a fresh question."""
    rng = random.Random(seed)

    def change(part: Node) -> Node:
        if isinstance(part, Num):
            old = float(part.text)
            if old >= 20:  # keep numbers near a round one, so that identities still help
                return Num(str(rng.choice([1, 2, 3, 4, 5]) * 100 + rng.choice([-3, -2, -1, 1, 2, 3])))
            return Num(str(rng.choice([n for n in range(2, 10) if n != old])))
        if isinstance(part, Pow):
            return Pow(change(part.base), part.exp)
        return rebuild(part, tuple(change(k) for k in kids_of(part)))

    for _ in range(20):
        fresh = change(node)
        if not same(fresh, node):
            return fresh
    letters = {"a": "p", "b": "q", "x": "y", "y": "z"}
    return _rename(node, letters)


def _rename(node: Node, letters: dict[str, str]) -> Node:
    if isinstance(node, Sym):
        return Sym(letters.get(node.name, node.name))
    return rebuild(node, tuple(_rename(k, letters) for k in kids_of(node)))
