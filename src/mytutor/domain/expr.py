"""Maths expressions: a small safe parser (never eval), and rendering as text, LaTeX, speech and SymPy."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

import sympy as sp

MAX_CHARS, MAX_DEPTH, MAX_POWER, MAX_DIGITS = 300, 25, 12, 12


class MathError(ValueError):
    """The text is not maths this app can read; the message is safe to show to a student."""


@dataclass(frozen=True)
class Num:
    text: str


@dataclass(frozen=True)
class Sym:
    name: str


@dataclass(frozen=True)
class Neg:
    arg: Node


@dataclass(frozen=True)
class Add:
    terms: tuple[Node, ...]


@dataclass(frozen=True)
class Mul:
    factors: tuple[Node, ...]


@dataclass(frozen=True)
class Div:
    top: Node
    bottom: Node


@dataclass(frozen=True)
class Pow:
    base: Node
    exp: Node


Node = Num | Sym | Neg | Add | Mul | Div | Pow

SUPERS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ", "0123456789n")
FRACTIONS = {"½": "(1/2)", "¼": "(1/4)", "¾": "(3/4)", "⅓": "(1/3)", "⅔": "(2/3)"}
REPLACEMENTS = [
    (r"\\left|\\right|\\displaystyle|\\,|\\;|\\!|\\ |\\quad|\$", " "),
    (r"\\(times|cdot|ast)|[×·∙⋅✕]", "*"),
    (r"\\div|÷", "/"),
    (r"[−–—‒]", "-"),
    (r"\\[dt]?frac\b", "\\\\frac"),
    (r"\\\{|\[", "("),
    (r"\\\}|\]", ")"),
    (r"\\lbrack", "("),
    (r"\\rbrack", ")"),
    (r"(?<=\d),(?=\d{2,3}\b)", ""),
]
TOKEN = re.compile(r"\s*(\\frac|\d+\.\d+|\d+|[A-Za-z]|[-+*/^(){}=])")


def normalise(text: str) -> str:
    """LaTeX, unicode or plain typing -> one plain form."""
    text = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ]+", lambda m: "^(" + m.group().translate(SUPERS) + ")", text)
    for symbol, plain in FRACTIONS.items():
        text = text.replace(symbol, plain)
    for pattern, plain in REPLACEMENTS:
        text = re.sub(pattern, plain, text)
    return text.strip().rstrip(".,;")


def tokenise(text: str) -> list[str]:
    if word := re.search(r"(?<![\\A-Za-z])[A-Za-z]{4,}", text):
        raise MathError(f"“{word.group()}” isn't maths. Write only the maths on this line.")
    if len(text) > MAX_CHARS:
        raise MathError("That line is too long to read.")
    plain, tokens, at = normalise(text), [], 0
    while at < len(plain):
        match = TOKEN.match(plain, at)
        if not match:
            if not plain[at:].strip():  # pragma: no cover - normalise() strips the end
                break
            raise MathError(f"I can't read “{plain[at:].strip()[:12]}” as maths.")
        tokens.append(match.group(1))
        at = match.end()
    return tokens


class _Parser:
    def __init__(self, tokens: list[str]) -> None:
        self.tokens, self.at, self.depth = tokens, 0, 0

    def peek(self) -> str:
        return self.tokens[self.at] if self.at < len(self.tokens) else ""

    def take(self, expected: str = "") -> str:
        token = self.peek()
        if not token or (expected and token != expected):
            raise MathError(f"Something is missing{f' (expected {expected})' if expected else ''}.")
        self.at += 1
        return token

    def expr(self) -> Node:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise MathError("Too many brackets.")
        terms = [self.signed()]
        while self.peek() in ("+", "-"):
            terms.append(self.signed())
        self.depth -= 1
        return terms[0] if len(terms) == 1 else Add(tuple(terms))

    def signed(self) -> Node:
        negative = False
        while self.peek() in ("+", "-"):
            negative ^= self.take() == "-"
        term = self.term()
        return Neg(term) if negative else term

    def term(self) -> Node:
        node = self.power()
        while True:
            token = self.peek()
            if token == "*":
                self.take()
                sign = self.peek() == "-"
                if sign:
                    self.take()
                right = self.power()
                node = _times(node, Neg(right) if sign else right)
            elif token == "/":
                self.take()
                bottom = self.power()
                if bottom == Num("0"):
                    raise MathError("You can't divide by zero.")
                node = Div(node, bottom)
            elif token and (token[0].isalnum() or token in ("(", "{", "\\frac")):
                if token[0].isdigit() and self.tokens[self.at - 1][0].isalnum():
                    raise MathError(f"Is “{self.tokens[self.at - 1]}{token}” a power? Write it as "
                                    f"{self.tokens[self.at - 1]}^{token}.")
                node = _times(node, self.power())
            else:
                return node

    def power(self) -> Node:
        base = self.atom()
        while self.peek() == "^":
            self.take()
            sign = self.peek() == "-"
            if sign:
                self.take()
            exponent = self.atom()
            if isinstance(exponent, Num) and Fraction(exponent.text) > MAX_POWER:
                raise MathError("That power is too big for me.")
            if isinstance(exponent, Pow) or (isinstance(base, Pow) and not isinstance(exponent, Num)):
                raise MathError("I can't read that power.")
            base = Pow(base, Neg(exponent) if sign else exponent)
        return base

    def atom(self) -> Node:
        token = self.take()
        if token == "\\frac":
            top, bottom = self.braced(), self.braced()
            if bottom == Num("0"):
                raise MathError("You can't divide by zero.")
            return Div(top, bottom)
        if token in ("(", "{"):
            inner = self.expr()
            self.take(")" if token == "(" else "}")
            return inner
        if token[0].isdigit():
            if len(token) > MAX_DIGITS:
                raise MathError("That number is too big for me.")
            return Num(token)
        if token[0].isalpha():
            return Sym(token)
        if token == "^":
            raise MathError("A small power needs something in front of it, like x^2.")
        if token in "+-*/=":
            raise MathError(f"A number or letter is missing next to “{token.replace('*', '×')}”.")
        raise MathError(f"I didn't expect “{token}” there.")

    def braced(self) -> Node:
        if self.peek() == "{":
            return self.atom()
        token = self.take()
        return Num(token[0]) if token[0].isdigit() else Sym(token)


def _times(left: Node, right: Node) -> Node:
    factors = left.factors if isinstance(left, Mul) else (left,)
    return Mul((*factors, right))


def parse(text: str) -> Node:
    parts = parse_line(text)
    if len(parts) != 1:
        raise MathError("I expected one expression, without an equals sign.")
    return parts[0]


def parse_line(text: str) -> list[Node]:
    """One written line: an expression, or a chain such as '(a+b)^2 = a^2 + 2ab + b^2' or '= 9'."""
    tokens = tokenise(text)
    if tokens and tokens[0] == "=":
        tokens = tokens[1:]
    if not tokens:
        raise MathError("There is nothing on this line.")
    parser, parts = _Parser(tokens), []
    while True:
        parts.append(parser.expr())
        if parser.at == len(tokens):
            return parts
        parser.take("=")


def to_sympy(node: Node) -> Any:
    match node:
        case Num(text):
            return sp.Rational(text)
        case Sym(name):
            return sp.Symbol(name)
        case Neg(arg):
            return -to_sympy(arg)
        case Add(terms):
            return sp.Add(*map(to_sympy, terms))
        case Mul(factors):
            return sp.Mul(*map(to_sympy, factors))
        case Div(top, bottom):
            below = to_sympy(bottom)
            if sp.expand(below) == 0:
                raise MathError("You can't divide by zero.")
            return to_sympy(top) / below
        case Pow(base, exp):  # pragma: no branch
            low, high = to_sympy(base), to_sympy(exp)
            if low == 0 and high.is_negative:
                raise MathError("You can't divide by zero.")
            return low**high


def from_sympy(value: Any) -> Node:
    """A SymPy polynomial or number as a tree, highest powers first."""
    return parse(sp.sstr(sp.expand(value), order="lex").replace("**", "^"))


def same(left: Node, right: Node) -> bool:
    difference = sp.fraction(sp.together(to_sympy(left) - to_sympy(right)))[0]
    return bool(sp.expand(difference) == 0)


def expanded(node: Node) -> Node:
    return from_sympy(to_sympy(node))


def symbols(node: Node) -> list[str]:
    return sorted({n.name for n in walk(node) if isinstance(n, Sym)})


def children(node: Node) -> tuple[Node, ...]:
    match node:
        case Neg(arg):
            return (arg,)
        case Add(items) | Mul(items):
            return items
        case Div(a, b) | Pow(a, b):
            return (a, b)
        case _:
            return ()


def rebuild(node: Node, kids: tuple[Node, ...]) -> Node:
    match node:
        case Neg():
            return Neg(kids[0])
        case Add():
            return Add(kids)
        case Mul():
            return Mul(kids)
        case Div():
            return Div(*kids)
        case Pow():
            return Pow(*kids)
        case _:
            return node


def walk(node: Node) -> Iterator[Node]:
    yield node
    for child in children(node):
        yield from walk(child)


def rewrites(node: Node, rule: Callable[[Node], list[Node]]) -> Iterator[Node]:
    """Every version of the tree in which `rule` has changed exactly one place."""
    yield from rule(node)
    kids = children(node)
    for i, child in enumerate(kids):
        for changed in rewrites(child, rule):
            yield rebuild(node, (*kids[:i], changed, *kids[i + 1 :]))


def substitute(node: Node, values: dict[str, str]) -> Node:
    if isinstance(node, Sym):
        return Num(values[node.name]) if node.name in values else node
    return rebuild(node, tuple(substitute(k, values) for k in children(node)))


# --- rendering -----------------------------------------------------------------------------------


def _level(node: Node) -> int:
    match node:
        case Add() | Neg():
            return 1
        case Mul() | Div():
            return 2
        case Pow():
            return 3
        case _:
            return 4


def _join_terms(terms: tuple[Node, ...], render: Callable[[Node], str], wrap: Callable[[str], str],
                plus: str, minus: str, first_minus: str) -> str:
    out = ""
    for i, term in enumerate(terms):
        negative = isinstance(term, Neg)
        body = term.arg if isinstance(term, Neg) else term
        text = wrap(render(body)) if _level(body) == 1 else render(body)
        out += (first_minus if negative else "") + text if i == 0 else (minus if negative else plus) + text
    return out


def latex(node: Node) -> str:
    def wrap(text: str) -> str:
        return f"({text})"

    match node:
        case Num(text) | Sym(text):
            return text
        case Neg(arg):
            return "-" + (wrap(latex(arg)) if _level(arg) == 1 else latex(arg))
        case Add(terms):
            return _join_terms(terms, latex, wrap, " + ", " - ", "-")
        case Mul(factors):
            out = ""
            for i, factor in enumerate(factors):
                text = wrap(latex(factor)) if _level(factor) == 1 else latex(factor)
                out += (r" \times " if i and text[0].isdigit() else "") + text
            return out
        case Div(top, bottom):
            return rf"\frac{{{latex(top)}}}{{{latex(bottom)}}}"
        case Pow(base, exp):  # pragma: no branch
            return (latex(base) if _level(base) == 4 else wrap(latex(base))) + f"^{{{latex(exp)}}}"


def plain(node: Node) -> str:
    """Readable text that parses back to the same tree value: (a + b)^2."""

    def wrap(text: str) -> str:
        return f"({text})"

    match node:
        case Num(text) | Sym(text):
            return text
        case Neg(arg):
            return "-" + (wrap(plain(arg)) if _level(arg) == 1 else plain(arg))
        case Add(terms):
            return _join_terms(terms, plain, wrap, " + ", " - ", "-")
        case Mul(factors):
            out = ""
            for i, factor in enumerate(factors):
                text = wrap(plain(factor)) if _level(factor) == 1 or isinstance(factor, Div) else plain(factor)
                out += (" × " if i and text[0].isdigit() else "") + text
            return out
        case Div(top, bottom):
            return (plain(top) if _level(top) > 2 else wrap(plain(top))) + "/" + (
                plain(bottom) if _level(bottom) > 2 else wrap(plain(bottom)))
        case Pow(base, exp):  # pragma: no branch
            return (plain(base) if _level(base) == 4 else wrap(plain(base))) + "^" + (
                plain(exp) if _level(exp) == 4 else wrap(plain(exp)))


def speech(node: Node) -> str:
    """How a teacher says it. Letters are capitals so that a voice reads 'A', not 'uh'."""
    match node:
        case Num(text):
            return text
        case Sym(name):
            return name.upper()
        case Neg(arg):
            return "minus " + speech(arg)
        case Add(terms):
            return _join_terms(terms, speech, lambda t: t, " plus ", " minus ", "minus ")
        case Mul(factors):
            simple = all(isinstance(f, Num | Sym | Pow) and not (isinstance(f, Pow) and _level(f.base) < 4)
                         for f in factors)
            numbers = sum(isinstance(f, Num) for f in factors)
            if simple and numbers <= 1:
                return " ".join(speech(f) for f in factors)
            return " times ".join(f"the bracket {speech(f)}" if _level(f) == 1 else speech(f) for f in factors)
        case Div(top, bottom):
            return f"{speech(top)} over {speech(bottom)}"
        case Pow(base, exp):  # pragma: no branch
            word = {"2": "squared", "3": "cubed"}.get(plain(exp), f"to the power {speech(exp)}")
            return f"{speech(base)}, the whole {word}," if _level(base) < 4 else f"{speech(base)} {word}"
