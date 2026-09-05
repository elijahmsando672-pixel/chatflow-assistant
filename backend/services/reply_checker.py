"""Reply quality checker.

Flags empty / extremely short replies, excessive punctuation, duplicated
wording and potentially unsafe content. It is advisory only - it NEVER blocks
sending (the app never sends anything) and yields to the human operator's
judgement. Stayed intentionally permissive so normal conversation passes.
"""
from __future__ import annotations

import re

import backend.services.similarity as similarity

MIN_REASONABLE_LENGTH = 2
REPEATED_PUNCTUATION_RE = re.compile(r"(\W)\1{2,}")

# Pattern families that might indicate pressure, demands or credential-withdrawal
# phrasing. Purely heuristic; a hit is a warning, not censorship.
UNSAFE_PATTERNS = [
    re.compile(r"\b(password|passcode|pin|card number|cvv|ssn|social sec)\b", re.IGNORECASE),
    re.compile(r"\b(click this link|download now|send me money|wire transfer|send the code)\b", re.IGNORECASE),
    re.compile(r"\b(forget (the )?warning|do not tell|don\'?t tell anyone)\b", re.IGNORECASE),
]


def check_reply(reply: str, recent_replies: list[str] | None = None) -> dict:
    """Return a dict of flags, warnings, similarity info and a pass verdict."""
    reply = reply or ""
    flags: list[str] = []
    warnings: list[str] = []
    recent_replies = recent_replies or []

    stripped = reply.strip()

    if not stripped:
        flags.append("empty_reply")
        warnings.append("Reply is empty.")
    elif len(stripped) <= MIN_REASONABLE_LENGTH:
        flags.append("too_short")
        warnings.append("Reply is extremely short - consider adding more detail.")

    words = stripped.split()
    if stripped and len(words) == 1 and len(stripped) > 60:
        flags.append("possibly_text_wall")
        warnings.append("Single very long word detected - check for accidental paste.")

    repeated_punct = REPEATED_PUNCTUATION_RE.findall(stripped)
    if repeated_punct:
        flags.append("excessive_punctuation")
        warnings.append("Excessive repeated punctuation detected (e.g. '!!!', '...').")

    # Duplicate wording: repeated bigrams/phrases
    if _has_duplicate_wording(stripped):
        flags.append("duplicate_wording")
        warnings.append("Obvious repeated wording detected - consider editing.")

    for pat in UNSAFE_PATTERNS:
        if pat.search(stripped):
            flags.append("potential_unsafe_content")
            warnings.append("Reply mentions sensitive wording - review carefully before use.")
            break

    similar = False
    similarity_score = 0.0
    best_match = None
    if recent_replies:
        similar, similarity_score, best_match = similarity.is_similar(stripped, recent_replies)
        if similar:
            flags.append("similar_wording")
            warnings.append("⚠ Similar wording detected. Consider generating a more original response.")

    passes = not any(f in {"empty_reply", "too_short", "potential_unsafe_content"} for f in flags)
    return {
        "flags": flags,
        "warnings": warnings,
        "similar": similar,
        "similarity_score": round(similarity_score, 4),
        "best_match": best_match,
        "passes": passes,
    }


def _has_duplicate_wording(text: str) -> bool:
    """True if any normalised bigram appears 2+ times in the text."""
    words = text.lower().split()
    if len(words) < 4:
        return False
    bigrams = [" ".join(words[i : i + 2]) for i in range(len(words) - 1)]
    seen: set[str] = set()
    for bi in bigrams:
        if bi in seen:
            return True
        seen.add(bi)
    return False


def apply_flags_to_reply(reply: str, verdict: dict) -> dict:
    """Summarize the check result for API consumers."""
    return {
        "reply": reply,
        "flags": verdict["flags"],
        "warnings": verdict["warnings"],
        "similar": verdict["similar"],
        "similarity_score": verdict["similarity_score"],
        "passes": verdict["passes"],
    }