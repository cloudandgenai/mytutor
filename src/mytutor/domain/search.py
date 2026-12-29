"""Finds the part of the book that fits a question (BM25 keyword ranking, no model needed)."""

from __future__ import annotations

import math
import re
from collections import Counter

from .book import Passage

COMMON = set([
    "the", "a", "an", "is", "are", "was", "of", "to", "in", "and", "or", "for", "on", "with", "that", "this",
    "it", "as", "by", "be", "we", "you", "i", "me", "my", "what", "how", "why", "does", "do", "can", "book",
    "about", "tell", "show", "say", "says", "page", "where", "which", "from",
])  # fmt: skip


def words(text: str) -> list[str]:
    """Cut to a stem, so cube, cubes and cubed count as one word."""
    found = [w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in COMMON]
    return [re.sub(r"y$", "i", re.sub(r"(ing|ed|es|s|ive|ion|e)$", "", w) or w) for w in found]


def scores(texts: list[str], query: str, k1: float = 1.4, b: float = 0.75) -> list[float]:
    """How well each text fits the query; 0 when it has none of its words."""
    docs = [Counter(words(t)) for t in texts]
    lengths = [sum(d.values()) for d in docs]
    average = (sum(lengths) / len(lengths) if lengths else 0) or 1
    out = [0.0] * len(texts)
    for word in set(words(query)):
        seen = sum(1 for d in docs if word in d)
        rarity = math.log(1 + (len(docs) - seen + 0.5) / (seen + 0.5))
        for i, (doc, length) in enumerate(zip(docs, lengths, strict=True)):
            out[i] += rarity * doc[word] * (k1 + 1) / (doc[word] + k1 * (1 - b + b * length / average))
    return out


def search(passages: list[Passage], query: str, limit: int = 2) -> list[Passage]:
    found = zip(scores([p.text for p in passages], query), passages, strict=True)
    return [p for _, p in sorted((x for x in found if x[0] > 0), key=lambda x: -x[0])[:limit]]
