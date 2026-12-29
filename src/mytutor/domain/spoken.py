"""Spoken maths ('a squared plus two a b') -> an expression; and what the student wants from Diya."""

from __future__ import annotations

import re

from .expr import MathError, Node, Sym, parse

UNITS = {w: i for i, w in enumerate(
    [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
    "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen",
])}  # fmt: skip
TENS = {w: 10 * i for i, w in enumerate([
    "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
], 2)}
WORDS = {
    "plus": "+", "add": "+", "minus": "-", "negative": "-", "subtract": "-", "times": "*", "into": "*",
    "multiplied": "*", "over": "/", "divided": "/", "squared": "^2", "square": "^2", "cubed": "^3", "cube": "^3",
    "open": "(", "close": ")", "half": "(1/2)",
}  # fmt: skip
NOT_MATHS = set([
    "i", "we", "no", "is", "it", "so", "my", "us", "if", "in", "on", "at", "or", "as", "an", "do", "go", "up",
    "he", "me", "hi", "ok", "oh", "um", "uh", "ah", "am", "you", "yes",
])
FILLER = {"by", "bracket", "brackets", "the", "of", "and", "whole"}
SOUNDS = {"be": "b", "bee": "b", "see": "c", "sea": "c", "ay": "a", "ex": "x", "why": "y", "pee": "p", "cue": "q",
          "are": "r", "to": "2", "too": "2", "for": "4", "won": "1"}  # fmt: skip

INTENTS: list[tuple[str, str]] = [
    ("repeat", r"\b(repeat|say (that|it) again|pardon|come again|once more|didn'?t hear)\b"),
    ("example", r"\b(example|similar one)\b"),
    ("book", r"\b(book|textbook|ncert|page)\b"),
    ("simpler", r"\b(simpl(er|ify it)|easier|easy way|slowly|basic)\b"),
    ("together", r"\b(solve it|do it with me|together|show me how|tell me the answer|give me the answer)\b"),
    ("picture", r"\b(draw|picture|diagram|show me|figure)\b"),
    ("why", r"\b(why|how come|what for|reason)\b"),
    ("stuck", r"\b(stuck|help|hint|don'?t (know|understand|get)|do not (know|understand)|not sure|no idea|"
              r"confus(ed|ing)|can'?t|clue|lost)\b"),
    ("yes", r"^\W*(yes|yeah|yep|right|correct|true|ok(ay)?|i see|got it|same)\b"),
    ("no", r"^\W*(no|nope|wrong|incorrect|false|not (right|correct|equal|true|the same)|different)\b"),
]  # fmt: skip


def intent(text: str) -> str:
    low = text.lower().replace("’", "'")
    return next((name for name, pattern in INTENTS if re.search(pattern, low)), "")


def _numbers(words: list[str]) -> list[str]:
    """'twenty five' -> 25, 'nine thousand nine hundred and four' -> 9904."""
    out: list[str] = []
    thousands, below = 0, -1  # below: the part under a thousand, -1 when no number is open
    for word in [*words, ""]:
        value = UNITS.get(word, TENS.get(word, -1))
        room = below < 0 or below % 100 == 0 or (below % 100 >= 20 and below % 10 == 0 and value < 10)
        if value >= 0 and room and (value or below < 0):
            below = max(below, 0) + value
        elif word == "hundred" and 0 < below < 100:
            below *= 100
        elif word == "thousand" and below > 0 and not thousands:
            thousands, below = below * 1000, 0
        elif word != "and" or below <= 0 or below % 100:
            if below >= 0:
                out.append(str(thousands + below))
            thousands, below = 0, value
            if value < 0 and word:
                out.append(word)
    return out


def _translate(word: str, sounds: bool, letters: set[str]) -> str | None:
    """Maths text for one word, '' to skip it, None when it isn't maths."""
    if word in WORDS:
        return WORDS[word]
    if word in FILLER:
        return ""
    if word in NOT_MATHS:
        return None
    if sounds and word in SOUNDS:
        return SOUNDS[word]
    if re.fullmatch(r"\d+(\.\d+)?|[a-z]|[-+*/^()=×−·]|\d+[a-z]{1,3}", word):
        return word
    return word if len(word) <= 3 and set(word) <= letters else None  # "ab" said as one word


def to_expression(text: str, letters: set[str] | None = None) -> Node | None:
    """The longest stretch of maths in what was said, or None. `letters` are the ones in the question."""
    low = text.lower().replace("’", "'").replace("²", " squared ").replace("³", " cubed ")
    low = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", low)
    low = re.sub(r"\bto the power( of)?\b|\bpower\b|\braised to\b", "^", low)
    low = re.sub(r"\b(is )?equal(s)?( to)?\b", "=", low)
    whole = re.search(r"\bwhole (squared?|cubed?)\b|\ball (squared|cubed)\b", low)
    low = re.sub(r"\bnegative\b", "minus", low)
    words = _numbers(re.findall(r"[a-z']+|\d+(?:\.\d+)?[a-z]*|[-+*/^()=×−·]", low))
    for sounds in (False, True):
        runs: list[list[str]] = [[]]
        for word in words:
            piece = _translate(word, sounds, letters or set())
            if piece is None or piece == "=":
                runs.append([])
            elif word == "into":
                runs[-1].append("into")
            elif piece:
                runs[-1].append(piece)
        for run in sorted(runs, key=len, reverse=True):
            node = _parse_run(run, bool(whole))
            if node is not None:
                return node
    return None


def _parse_run(run: list[str], whole: bool) -> Node | None:
    if not run:
        return None
    if whole and run[-1] in ("^2", "^3") and len(run) > 2:
        run = ["(", *run[:-1], ")", run[-1]]
    if "into" in run:  # "x plus 2 into x plus 3" means (x + 2)(x + 3)
        at = run.index("into")
        sides = [run[:at], [r if r != "into" else "*" for r in run[at + 1 :]]]
        if all(any(p in "+-" for p in side[1:]) for side in sides):
            sides = [["(", *side, ")"] for side in sides]
        run = [*sides[0], "*", *sides[1]]
    text = " ".join(run)
    text += " )" * max(0, text.count("(") - text.count(")"))
    try:
        node = parse(text)
    except MathError:
        return None
    return node if not isinstance(node, Sym) or len(run) == 1 else None
