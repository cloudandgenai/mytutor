"""PDF textbook -> text lines that keep powers (as ^) and stacked fractions, using character positions."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pdfplumber

from ..domain.lessons import Heading

Char = dict[str, Any]
MINUS = str.maketrans({"–": "-", "−": "-", "—": "-", "\u00a0": " ", "\uf0b4": "×", "’": "'", "‘": "'"})


@dataclass(frozen=True)
class PageText:
    number: int  # position in the PDF, from 1
    lines: list[str]
    headings: list[Heading] = field(default_factory=list)


def read_pages(path: Path) -> list[PageText]:
    pages = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, 1):
            rules = [r for r in [*page.lines, *page.rects] if r["height"] < 1.5 and 3 < r["width"] < 90]
            chars = [c for c in page.chars if c.get("upright", True)]
            pages.append(PageText(i, page_lines(chars, rules), headings(chars, float(page.height))))
            page.close()
    return pages


def headings(chars: list[Char], height: float, smallest: float = 13.5) -> list[Heading]:
    """Lines in a large or bold heading font, top to bottom."""
    rows: list[list[Char]] = []
    big = [c for c in chars if c["size"] >= smallest and ("Bold" in c.get("fontname", "") or c["size"] >= 24)]
    for c in sorted(big, key=lambda c: (c["bottom"], c["x0"])):
        if rows and abs(rows[-1][0]["bottom"] - c["bottom"]) <= 3 and abs(rows[-1][0]["size"] - c["size"]) < 2:
            rows[-1].append(c)
        else:
            rows.append([c])
    return [Heading(re.sub(r"\s+", " ", text), round(row[0]["size"], 1), row[0]["bottom"] / height)
            for row in rows if (text := _join(row))]


def page_lines(chars: list[Char], rules: list[Char]) -> list[str]:
    chars = _fractions([c for c in chars if c["text"].strip() or c["text"] == " "], rules)
    normal = chars
    rows: list[list[Char]] = []
    for c in sorted((c for c in chars if not _is_small(c, normal)), key=lambda c: (c["bottom"], c["x0"])):
        if rows and abs(rows[-1][0]["bottom"] - c["bottom"]) <= 4:
            rows[-1].append(c)
        else:
            rows.append([c])
    for c in (c for c in chars if _is_small(c, normal) and c["text"].strip()):
        home = _row_of_power(c, rows)
        if home is not None:
            home.append({**c, "power": True})
    return [text for row in rows if (text := _join(row))]


def _is_small(c: Char, normal: list[Char]) -> bool:
    """A raised or lowered character: clearly smaller than the text it sits beside."""
    if c.get("fraction") or not c["text"].strip():
        return False
    beside = [n["size"] for n in normal
              if -2 <= c["x0"] - n["x1"] < 6 and n is not c and abs(n["bottom"] - c["bottom"]) < 14]
    return bool(beside) and c["size"] < 0.75 * max(beside)


def _row_of_power(c: Char, rows: list[list[Char]]) -> list[Char] | None:
    best, nearest = None, 12.0
    for row in rows:
        lift = row[0]["bottom"] - c["bottom"]
        touching = any(-2 <= c["x0"] - n["x1"] < 6 for n in row if n["text"].strip())
        if 1.5 < lift < nearest and touching:
            best, nearest = row, lift
    return best


def _fractions(chars: list[Char], rules: list[Char]) -> list[Char]:
    """Text just above and just below a short rule becomes one '(top)/(bottom)' character."""
    for rule in rules:
        if any(r is not rule and abs(r["top"] - rule["top"]) < 1 and min(abs(r["x0"] - rule["x1"]),
               abs(r["x1"] - rule["x0"])) < 1.5 for r in rules):
            continue  # a table border, not a fraction
        left, right, y = rule["x0"] - 2, rule["x1"] + 2, rule["top"]
        inside = [c for c in chars if left <= (c["x0"] + c["x1"]) / 2 <= right and c["text"].strip()]
        above = [c for c in inside if 0 <= y - c["bottom"] + 4 < 12 and c["bottom"] <= y + 3]
        below = [c for c in inside if -3 <= c["top"] - y < 9 and c["bottom"] > y + 4]
        if not above or not below:
            continue
        used = {id(c) for c in (*above, *below)}
        chars = [c for c in chars if id(c) not in used]
        size = max(c["size"] for c in above)
        chars.append({"text": f"(({_part(above)})/({_part(below)}))", "x0": rule["x0"], "x1": rule["x1"],
                      "bottom": y + size * 0.55, "top": y - size, "size": size * 1.2, "fraction": True})
    return chars


def _part(chars: list[Char]) -> str:
    base = max(c["bottom"] for c in chars)
    size = max(c["size"] for c in chars)
    return _join([{**c, "power": c["size"] < 0.75 * size and base - c["bottom"] > 1.5} for c in chars])


def _join(row: list[Char]) -> str:
    out, power, end = "", "", None
    for c in sorted(row, key=lambda c: (c["x0"], bool(c.get("power")))):
        if c.get("power"):
            power += c["text"]
            end = c["x1"]
            continue
        if power and c["text"].strip():
            out, power = _raise(out, power), ""
        if end is not None and c["x0"] - end > c["size"] * 0.25 and c["text"] != " " and not out.endswith(" "):
            out += "   " if c["x0"] - end > c["size"] * 2 else " "
        out += c["text"]
        end = c["x1"]
    if power:
        out = _raise(out, power)
    return out.translate(MINUS).strip()


def _raise(out: str, power: str) -> str:
    kept = out.rstrip()
    return f"{kept}^{power if len(power) == 1 else f'({power})'}" + out[len(kept) :]
