"""Tidies what the handwriting model returns. It only uses which letters the question contains,
never the expected answer, so a student's mistake is never 'corrected' into a right line."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .expr import MathError, parse_line, plain

LOOKALIKES: dict[str, str] = {
    r"\rho": "p", r"\theta": "0", r"\vert": "1", "|": "1", r"\pi": "x", r"\alpha": "a", r"\gamma": "r",
    r"\chi": "x", r"\varkappa": "x", r"\beta": "b", r"\nu": "v", r"\mu": "u", r"\ell": "l", r"\omega": "w",
    r"\in": "e", r"\varepsilon": "e", r"\epsilon": "e", r"\sigma": "6", r"\times": "x", r"\cdot": ".",
}  # fmt: skip
LETTERS: dict[str, str] = {
    "o": "0", "l": "1", "i": "1", "s": "5", "g": "9a", "q": "9a", "z": "2", "b": "6", "y": "4", "t": "+",
    "d": "a", "v": "ur", "u": "v", "n": "x", "x": "n", "c": "e", "e": "c", "p": "9", "a": "9", "r": "v", "k": "x",
}  # fmt: skip


def tidy(text: str, letters: set[str]) -> str:
    text = re.sub(r"\\(?:left|right|,|;|!|quad)(?![a-z])|\\ ", " ", text)
    text = re.sub(r"\\[\[\]()]", " ", text)  # \[ ... \] around the whole formula
    text = re.sub(r"\\(?:boldsymbol|math(?:bf|rm|it|sf|bb|cal)|text(?:bf|it)?)(?![a-z])", " ", text)  # styling only
    text = re.sub(r"\\[dt]frac", r"\\frac", text)
    text = re.sub(r"(?<=[\d.])\s+(?=[\d.])", "", text)
    text = re.sub(r"\\frac ([^\s{}\\]) ([^\s{}\\])", r"\\frac{\1}{\2}", text)
    out = []
    for token in re.findall(r"\\[a-zA-Z]+|\s+|.", text):
        plain = token
        if token in LOOKALIKES and token not in (r"\times", r"\cdot"):
            plain = LOOKALIKES[token]
        if len(plain) == 1 and plain.isalpha() and plain not in letters:
            plain = _fit(plain, letters)
        out.append(plain)
    return re.sub(r"\s+", " ", re.sub(r"(?<=[\d.])\s+(?=[\d.])", "", "".join(out))).strip()


def _fit(letter: str, letters: set[str]) -> str:
    if letter.swapcase() in letters:
        return letter.swapcase()
    if letter == "G":
        return "6"
    for option in LETTERS.get(letter.lower(), ""):
        if not option.isalpha() or option in letters:
            return option
    return letter


@dataclass(frozen=True)
class Reading:
    text: str
    sure: bool


def understand(raw: str, certainty: float, letters: set[str], sure_from: float) -> Reading:
    """The model's text as neat maths. Not sure unless it is certain and it makes sense as maths."""
    clean = tidy(raw, letters)
    try:
        neat = " = ".join(plain(part) for part in parse_line(clean))
    except MathError:
        return Reading("" if "\\" in clean else clean, False)  # leftover code would only confuse a student
    return Reading(f"= {neat}" if clean.startswith("=") else neat, certainty >= sure_from)
