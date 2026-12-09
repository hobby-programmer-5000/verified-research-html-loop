"""Hangul choseong (initial consonant) search.

Spec: loop/01-research/spec.md. Constants follow the Hangul syllable
decomposition used by the Unicode Character Database: precomposed syllables
U+AC00..U+D7A3, choseong index = (code point - 0xAC00) // 588.
"""
from __future__ import annotations

import unicodedata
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
    """Map conjoining choseong U+1100..U+1112 to its compatibility letter (AC-4)."""
    offset = ord(q) - L_BASE
    if 0 <= offset < L_COUNT:
        return CHOSEONG_COMPAT[offset]
    return q


def _char_matches(q: str, t: str) -> bool:
    if q == t:
        return True
    return q in _COMPAT_SET and choseong(t) == q


class ChosungIndex:
    """Searchable list of strings; search() returns matching indices in input order."""

    def __init__(self, items: Iterable[str]):
        texts: list[str] = []
        for item in items:
            if not isinstance(item, str):
                raise TypeError(f"items must be str, got {type(item).__name__}")
            texts.append(unicodedata.normalize("NFC", item))
        self._texts: Sequence[str] = texts

    def __len__(self) -> int:
        return len(self._texts)

    def search(self, query: str) -> list[int]:
        if not isinstance(query, str):
            raise TypeError(f"query must be str, got {type(query).__name__}")
        q = [_normalize_query_char(c) for c in unicodedata.normalize("NFC", query)]
        if not q:
            return list(range(len(self._texts)))
        hits = []
        for i, text in enumerate(self._texts):
            for start in range(len(text) - len(q) + 1):
                if all(_char_matches(qc, text[start + j]) for j, qc in enumerate(q)):
                    hits.append(i)
                    break
        return hits
