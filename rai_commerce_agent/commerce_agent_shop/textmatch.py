"""Matching text for product search. Pure: no database, no Frappe.

Customers write Bangla and English, often mixed. Matching uses Unicode NFC, drops zero-width
joiners (typed inconsistently in Bangla), converts Bangla digits to Latin digits, lower-cases and
collapses spaces. It does not transliterate between scripts: a Latin query finds a Bangla name only
through an alias the shop added.
"""

from __future__ import annotations

import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "‌‍​﻿"))
_BANGLA_DIGITS = {ord(c): str(i) for i, c in enumerate("০১২৩৪৫৬৭৮৯")}
_SPACES = re.compile(r"\s+")
_TOKEN_SPLIT = re.compile(r"[\s,;|/()\[\]{}\-_.]+")


def normalise(text: str | None) -> str:
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text).translate(_ZERO_WIDTH).translate(_BANGLA_DIGITS)
    return _SPACES.sub(" ", text.casefold()).strip()


def tokens(text: str | None) -> list[str]:
    return [t for t in _TOKEN_SPLIT.split(normalise(text)) if t]


def split_aliases(raw: str | None) -> list[str]:
    """Aliases are one per line; commas, semicolons and pipes also separate (CSV friendliness)."""
    parts = re.split(r"[\n\r;|,]+", raw or "")
    return [p.strip() for p in parts if p.strip()]


def score(query: str, item_code: str, item_name: str, aliases: list[str], description: str = "") -> int:
    """0 means no match. Exact alias or code beats exact name beats partial matches."""
    q = normalise(query)
    q_tokens = tokens(query)
    if not q or not q_tokens:
        return 0
    code, name = normalise(item_code), normalise(item_name)
    alias_norm = [normalise(a) for a in aliases]
    if q == code or q in alias_norm:
        return 100
    if q == name:
        return 90
    haystacks = [name, *alias_norm, code]
    best = 0
    for h in haystacks:
        if q in h:  # whole query inside a name or alias
            best = max(best, 70)
    # every query token appears in the name, an alias, or the description
    pool_tokens = set()
    for h in [name, code, *alias_norm]:
        pool_tokens.update(tokens(h))
    desc_tokens = set(tokens(description))
    if all(t in pool_tokens or any(t in p for p in pool_tokens) or t in desc_tokens for t in q_tokens):
        best = max(best, 50 if all(t in pool_tokens for t in q_tokens) else 40)
    return best
