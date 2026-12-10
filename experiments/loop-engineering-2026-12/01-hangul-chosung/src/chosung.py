"""Hangul choseong (initial consonant) search.

Spec: loop/01-research/spec.md. Constants follow the Hangul syllable
decomposition used by the Unicode Character Database: precomposed syllables
U+AC00..U+D7A3, choseong index = (code point - 0xAC00) // 588.
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from typing import Iterable, Sequence

S_BASE = 0xAC00
L_BASE = 0x1100
L_COUNT = 19
N_COUNT = 21 * 28  # VCount * TCount
S_COUNT = L_COUNT * N_COUNT

# Hangul Compatibility Jamo for the 19 modern choseong U+1100..U+1112, in order.
CHOSEONG_COMPAT: tuple[str, ...] = tuple("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ")
_COMPAT_SET = frozenset(CHOSEONG_COMPAT)


def choseong(ch: str) -> str | None:
    """Return the compatibility-jamo choseong of a precomposed syllable, else None."""
    if len(ch) != 1:
        raise ValueError("choseong() expects a single character")
    index = ord(ch) - S_BASE
    if 0 <= index < S_COUNT:
        return CHOSEONG_COMPAT[index // N_COUNT]
    return None


def _normalize_query_char(q: str) -> str:
    """Map conjoining choseong U+1100..U+1112 to its compatibility letter (AC-4); other chars unchanged."""
    offset = ord(q) - L_BASE
    if 0 <= offset < L_COUNT:
        return CHOSEONG_COMPAT[offset]
    return q


def _char_pattern(q: str) -> str:
    """Regex fragment for one query char q, as written in the query (D-1, D-4).

    The syllables sharing choseong index L form one contiguous block
    U+AC00 + L*588 .. U+AC00 + L*588 + 587, so a choseong letter becomes
    one character class: the letter itself plus that block. A conjoining
    choseong U+1100..U+1112 also matches itself (D-1(a)) besides its
    compatibility letter (AC-4).
    """
    letter = _normalize_query_char(q)
    if letter in _COMPAT_SET:
        lo = S_BASE + CHOSEONG_COMPAT.index(letter) * N_COUNT
        own = re.escape(q) if letter != q else ""
        return f"[{own}{re.escape(letter)}{chr(lo)}-{chr(lo + N_COUNT - 1)}]"
    return re.escape(q)


# Joins texts into one string for a single regex scan; a match cannot cross a
# text boundary unless the query itself contains this character.
_SEP = "\n"


def _char_matches(q: str, t: str) -> bool:
    if q == t:  # D-1(a): the query char as written
        return True
    letter = _normalize_query_char(q)  # AC-4
    return letter in _COMPAT_SET and (letter == t or choseong(t) == letter)


class ChosungIndex:
    """Searchable list of strings; search() returns matching indices in input order."""

    def __init__(self, items: Iterable[str]):
        texts: list[str] = []
        for item in items:
            if not isinstance(item, str):
                raise TypeError(f"items must be str, got {type(item).__name__}")
            texts.append(unicodedata.normalize("NFC", item))
        self._texts: Sequence[str] = texts
        self._blob = _SEP.join(texts)
        starts, offset = [], 0
        for text in texts:
            starts.append(offset)
            offset += len(text) + 1
        self._starts = starts

    def __len__(self) -> int:
        return len(self._texts)

    def search(self, query: str) -> list[int]:
        if not isinstance(query, str):
            raise TypeError(f"query must be str, got {type(query).__name__}")
        q = list(unicodedata.normalize("NFC", query))  # D-5; AC-4 mapping happens per char in the matchers
        if not q:
            return list(range(len(self._texts)))
        if _SEP not in q:
            return self._search_blob(q)
        return self._search_naive(q)

    def _search_blob(self, q: list[str]) -> list[int]:
        pattern = re.compile("".join(_char_pattern(c) for c in q))
        blob, starts, n = self._blob, self._starts, len(self._starts)
        hits: list[int] = []
        pos = 0
        while True:
            m = pattern.search(blob, pos)
            if m is None:
                return hits
            i = bisect_right(starts, m.start()) - 1
            hits.append(i)
            if i + 1 >= n:
                return hits
            pos = starts[i + 1]

    def _search_naive(self, q: list[str]) -> list[int]:
        hits = []
        for i, text in enumerate(self._texts):
            for start in range(len(text) - len(q) + 1):
                if all(_char_matches(qc, text[start + j]) for j, qc in enumerate(q)):
                    hits.append(i)
                    break
        return hits
