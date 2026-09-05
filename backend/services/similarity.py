"""Similarity detection to help users avoid repetitive replies.

Uses token-based Jaccard similarity combined with difflib SequenceMatcher for
near-duplicate detection. Deliberately simple and transparent - it is a writing
quality aid, not platform evasion.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Iterable

_TOKEN_RE = re.compile(r"[a-z0-9']+", re.IGNORECASE)

# Threshold above which two replies are considered "similar".
HIGH_SIMILARITY_THRESHOLD = 0.75


def normalize_text(text: str) -> str:
    """Lowercase, strip punctuation and collapse whitespace."""
    return " ".join(_TOKEN_RE.findall(text.lower()))


def tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def jaccard_similarity(a: str, b: str) -> float:
    """Jaccard index over token sets. 0 = disjoint, 1 = identical set."""
    ta = tokenize(a)
    tb = tokenize(b)
    if not ta and not tb:
        return 1.0
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    return inter / union


def sequence_similarity(a: str, b: str) -> float:
    """SequenceMatcher ratio over normalized strings."""
    return SequenceMatcher(None, normalize_text(a), normalize_text(b)).ratio()


def similarity_score(a: str, b: str) -> float:
    """Blend token similarity and string-sequence similarity."""
    return (jaccard_similarity(a, b) + sequence_similarity(a, b)) / 2.0


def find_most_similar(reply: str, recent_replies: Iterable[str]) -> tuple[float, str | None]:
    """Return (best_score, best_match) against a collection of recent replies."""
    best_score = 0.0
    best_match = None
    for other in recent_replies:
        other = other or ""
        if not other.strip():
            continue
        score = similarity_score(reply, other)
        if score > best_score:
            best_score = score
            best_match = other
    return best_score, best_match


def is_similar(reply: str, recent_replies: Iterable[str], threshold: float = HIGH_SIMILARITY_THRESHOLD) -> tuple[
    bool, float, str | None
]:
    """Return (is_similar, best_score, best_match) or (False, 0, None)."""
    score, match = find_most_similar(reply, recent_replies)
    return score >= threshold, score, match