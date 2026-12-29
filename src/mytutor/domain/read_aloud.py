"""Book lines -> the sentences worth reading aloud. Figures, tables and lone formulas are left to the page picture."""

from __future__ import annotations

import re

NOISE = re.compile(r"iinndddd|\.indd|^Reprint\b|\| *Grade \d|^\d{1,3}$|^(Math|Talk|Try This)$")
WORD = re.compile(r"[A-Za-z]{2,}")
SPOKEN = [
    (r"\(\((\w+)\)/\((\w+)\)\)", r" \1 over \2 "), (r"\)\^2", ", all squared "),
    (r"\)\^3", ", all cubed "), (r"\^\(([^()]*)\)", r" to the power \1 "), (r"\^2", " squared "),
    (r"\^3", " cubed "), (r"\^(\w)", r" to the power \1 "), (r"×", " times "), (r"÷", " divided by "),
    (r"(\d) ?: ?(?=\d)", r"\1 to "), (r"=", " equals "), (r"\+", " plus "),
    (r"((?:\d|\)|\b[a-z])) - (?=(\d|\w\b|\())", r"\1 minus "),
    (r" - ", ", "), (r"\bsq\. ", "square "), (r"[()\[\]]", " "), (r"\s+([.,?!:;])", r"\1"), (r"\s+", " "),
]  # fmt: skip


def letters(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def without_noise(lines: list[str], title: str) -> list[str]:
    """Drops page numbers, printer's marks and the chapter title repeated at the top of the page."""
    return [x for x in lines if not NOISE.search(x) and not (title and letters(x) == letters(title))]


def sentences(lines: list[str], headings: list[str]) -> list[str]:
    titles = {letters(h) for h in headings}
    paragraphs, text = [], ""
    for line in lines:
        if letters(line) in titles:
            text = ""
            continue
        line = re.sub(r"\s(Math|Talk)$", "", line)  # a sticker in the margin
        unfinished = bool(text) and not re.search(r"[.?!:]$", text)
        if not unfinished:  # in the middle of a sentence, "23." is its last word and not a question number
            line = re.sub(r"^(\d{1,2}\.|\(\w{1,3}\)|[•●])\s+", "", line)
        line = re.split(r"\s{3,}", line)[0].strip()
        words, tokens = len(WORD.findall(line)), len(line.split())
        if words * 2 >= tokens and (words >= 4 or (unfinished and words)):
            text = f"{text} {line}" if unfinished else line
            if not unfinished:
                paragraphs.append(text)
            paragraphs[-1] = text
        else:
            if unfinished and (end := re.match(r"[^.?!=]*[A-Za-z]{2}[.?!](?=\s)", line)):
                paragraphs[-1] = f"{text} {end[0]}"
            text = ""
    found = [s for p in paragraphs for s in re.split(r"(?<=[.?!])\s+(?=[A-Z0-9\"“(])", p)]
    found = [s for s in found if not re.search(r"=\s*[\u00b2\u00b3]|\s\.$", s)]  # a root sign the PDF text has lost
    return [s for s in found if re.match(r"[A-Z0-9\"“(]", s) and re.search(r"[.?!:]$", s) and len(WORD.findall(s)) >= 4]


def aloud(text: str) -> str:
    for pattern, spoken in SPOKEN:
        text = re.sub(pattern, spoken, text)
    return text.strip()


def printed(text: str) -> str:
    """60^2 as it looks in the book: 60²."""
    small = str.maketrans("0123456789n", "⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ")
    return re.sub(r"\^(?:\(([\dn]+)\)|([\dn])(?!\w))", lambda m: (m[1] or m[2]).translate(small), text)
