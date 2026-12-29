"""Typical wrong moves, as rewrites. If one of them turns the previous line into what the student wrote,
that is the likely cause. No AI: every guess is confirmed by algebra."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import sympy as sp

from .expr import Add, Mul, Neg, Node, Num, Pow, Sym, from_sympy, rewrites, same, symbols, to_sympy

TWO = Num("2")


@dataclass(frozen=True)
class Mistake:
    id: str
    term: Node | None = None  # the term that is wrong or missing, when known


def _magnitude(node: Node) -> Node:
    return node.arg if isinstance(node, Neg) else node


def _square_of_two(node: Node) -> tuple[Node, Node, bool] | None:
    """(a, b, minus?) for (a ± b)^2."""
    if isinstance(node, Pow) and node.exp == TWO and isinstance(node.base, Add) and len(node.base.terms) == 2:
        first, second = node.base.terms
        return first, _magnitude(second), isinstance(second, Neg)
    return None


def square_each_part(node: Node) -> list[Node]:
    if isinstance(node, Pow) and isinstance(node.base, Add) and isinstance(node.exp, Num):
        powers = tuple(Pow(_magnitude(t), node.exp) for t in node.base.terms)
        signed = tuple(Neg(p) if isinstance(t, Neg) else p for p, t in zip(powers, node.base.terms, strict=True))
        return [Add(powers), Add(signed)]
    return []


def middle_not_doubled(node: Node) -> list[Node]:
    if parts := _square_of_two(node):
        a, b, minus = parts
        middle = Mul((a, b))
        return [Add((Pow(a, TWO), Neg(middle) if minus else middle, Pow(b, TWO)))]
    return []


def middle_sign(node: Node) -> list[Node]:
    if parts := _square_of_two(node):
        a, b, minus = parts
        middle = Mul((TWO, a, b))
        return [Add((Pow(a, TWO), middle if minus else Neg(middle), Pow(b, TWO)))]
    return []


def last_square_negative(node: Node) -> list[Node]:
    if (parts := _square_of_two(node)) and parts[2]:
        a, b, _ = parts
        return [Add((Pow(a, TWO), Neg(Mul((TWO, a, b))), Neg(Pow(b, TWO))))]
    return []


def first_and_last_only(node: Node) -> list[Node]:
    if isinstance(node, Mul) and len(node.factors) == 2:
        left, right = node.factors
        if isinstance(left, Add) and isinstance(right, Add) and len(left.terms) == len(right.terms) == 2:
            return [Add((Mul((left.terms[0], right.terms[0])), Mul((left.terms[1], right.terms[1]))))]
    return []


def first_term_only(node: Node) -> list[Node]:
    if isinstance(node, Mul) and len(node.factors) == 2:
        outer, inner = node.factors
        if isinstance(inner, Add) and not isinstance(outer, Add):
            return [Add((Mul((outer, inner.terms[0])), *inner.terms[1:]))]
    return []


def minus_not_shared(node: Node) -> list[Node]:
    out: list[Node] = []
    if isinstance(node, Neg):
        inner = node.arg
        if isinstance(inner, Add):
            out.append(Add((Neg(inner.terms[0]), *inner.terms[1:])))
        if isinstance(inner, Mul) and len(inner.factors) == 2 and isinstance(inner.factors[1], Add):
            outer, group = inner.factors[0], inner.factors[1]
            out.append(Add((Neg(Mul((outer, group.terms[0]))), *(Mul((outer, t)) for t in group.terms[1:]))))
    return out


def number_not_powered(node: Node) -> list[Node]:
    if isinstance(node, Pow) and isinstance(node.base, Mul) and isinstance(node.base.factors[0], Num):
        number, *rest = node.base.factors
        return [Mul((number, *(Pow(f, node.exp) for f in rest)))]
    return []


def power_as_times(node: Node) -> list[Node]:
    if isinstance(node, Pow) and isinstance(node.exp, Num) and not isinstance(node.base, Add):
        return [Mul((node.exp, node.base))]
    return []


def powers_multiplied(node: Node) -> list[Node]:
    if isinstance(node, Mul) and len(node.factors) == 2:
        left, right = node.factors
        if (isinstance(left, Pow) and isinstance(right, Pow) and left.base == right.base
                and isinstance(left.exp, Num) and isinstance(right.exp, Num)):
            return [Pow(left.base, Num(str(Fraction(left.exp.text) * Fraction(right.exp.text))))]
    return []


def unlike_terms_joined(node: Node) -> list[Node]:
    if isinstance(node, Add) and len(node.terms) == 2:
        coefficients, letters = [], []
        for term in node.terms:
            number, rest = to_sympy(term).as_coeff_Mul()
            coefficients.append(number)
            letters.append(rest)
        if letters[0] != letters[1]:
            joined = letters[0] * letters[1]
            return [from_sympy(sum(coefficients) * joined), from_sympy(coefficients[0] * coefficients[1] * joined)]
    return []


RULES: dict[str, Callable[[Node], list[Node]]] = {
    "square_each_part": square_each_part,
    "middle_not_doubled": middle_not_doubled,
    "middle_sign": middle_sign,
    "last_square_negative": last_square_negative,
    "first_and_last_only": first_and_last_only,
    "minus_not_shared": minus_not_shared,
    "first_term_only": first_term_only,
    "number_not_powered": number_not_powered,
    "power_as_times": power_as_times,
    "powers_multiplied": powers_multiplied,
    "unlike_terms_joined": unlike_terms_joined,
}


def _terms(value: Any) -> dict[Any, Any]:
    return dict(sp.expand(value).as_coefficients_dict())


def slip(correct: Node, written: Node) -> Mistake:
    """One wrong term, when everything else agrees."""
    right, wrong = _terms(to_sympy(correct)), _terms(to_sympy(written))
    changed = [m for m in {**right, **wrong} if right.get(m, 0) != wrong.get(m, 0)]
    if len(changed) == 2:
        for lost, extra in (changed, changed[::-1]):
            if lost not in wrong and extra not in right and right[lost] == wrong[extra] and extra != 1:
                return Mistake("power_slip", from_sympy(wrong[extra] * extra))
    if len(changed) != 1:
        return Mistake("unknown")
    monomial = changed[0]
    good, bad = right.get(monomial, 0), wrong.get(monomial, 0)
    if not symbols(correct):
        return Mistake("arithmetic_slip")
    if bad == 0:
        return Mistake("missing_term", from_sympy(good * monomial))
    if good == 0:
        return Mistake("extra_term", from_sympy(bad * monomial))
    return Mistake("sign_slip" if good == -bad else "number_slip", from_sympy(bad * monomial))


def diagnose(previous: Node, written: Node) -> Mistake:
    for name, rule in RULES.items():
        for wrong in rewrites(previous, rule):
            if same(wrong, written) and not same(wrong, previous):
                return Mistake(name)
    return slip(previous, written)


def wrong_versions(node: Node) -> list[tuple[str, Node]]:
    """What students who make each typical mistake would write, without duplicates."""
    out: list[tuple[str, Node]] = []
    for name, rule in RULES.items():
        for wrong in rewrites(node, rule):
            if not same(wrong, node) and not any(same(wrong, seen) for _, seen in out):
                out.append((name, wrong))
    return out


__all__ = ["RULES", "Mistake", "Sym", "diagnose", "slip", "wrong_versions"]
