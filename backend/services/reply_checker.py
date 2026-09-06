"""Reply quality checker.

Flags empty / extremely short replies, excessive punctuation, duplicated
wording and potentially unsafe content. Also provides a simple writing-quality
score (Excellent / Good / Needs Improvement). This is advisory only - it NEVER
blocks sending (the app never sends anything) and yields to the human
operator's judgement.
"""
from __future__ import annotations

import re

import backend.services.similarity as similarity

MIN_REASONABLE_LENGTH = 15
REPEATED_PUNCTUATION_RE = re.compile(r"(\W)\1{2,}")
EXCESSIVE_EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]{3,}")

# Pattern families that might indicate pressure, demands or credential-withdrawal
# phrasing. Purely heuristic; a hit is a warning, not censorship.
UNSAFE_PATTERNS = [
    re.compile(r"\b(password|passcode|pin|card number|cvv|ssn|social sec)\b", re.IGNORECASE),
    re.compile(r"\b(click this link|download now|send me money|wire transfer|send the code)\b", re.IGNORECASE),
    re.compile(r"\b(forget (the )?warning|do not tell|don\'?t tell anyone)\b", re.IGNORECASE),
]

# Phrases that sound generic/robotic and can be flagged as helping the user
# avoid repetitive writing.
ROBOTIC_PHRASES = [
    "I hope this message finds you well",
    "I am writing to let you know",
    "please be advised",
    "as per your request",
    "for your convenience",
    "in accordance with",
    "per our conversation",
    "it has come to our attention",
    "we value your business",
    "your satisfaction is our priority",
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
    elif len(stripped) > 2000:
        flags.append("excessive_length")
        warnings.append("Reply is very long - consider tightening it for clarity.")

    words = stripped.split()
    if stripped and len(words) == 1 and len(stripped) > 60:
        flags.append("possibly_text_wall")
        warnings.append("Single very long word detected - check for accidental paste.")

    repeated_punct = REPEATED_PUNCTUATION_RE.findall(stripped)
    if repeated_punct:
        flags.append("excessive_punctuation")
        warnings.append("Excessive repeated punctuation detected (e.g. '!!!', '...').")

    if EXCESSIVE_EMOJI_RE.search(stripped):
        flags.append("excessive_emojis")
        warnings.append("Excessive emoji usage detected - consider moderating.")

    # Duplicate wording: repeated bigrams/phrases
    if _has_duplicate_wording(stripped):
        flags.append("duplicate_wording")
        warnings.append("Obvious repeated wording detected - consider editing.")

    # Grammar / unclear wording heuristics
    if _has_grammar_issue(stripped):
        flags.append("grammar_issue")
        warnings.append("Possible grammar issue detected - review the sentence structure.")

    if _is_unclear(stripped):
        flags.append("unclear_wording")
        warnings.append("Wording may be unclear - consider rephrasing for clarity.")

    for phrase in ROBOTIC_PHRASES:
        if phrase.lower() in stripped.lower():
            flags.append("robotic_language")
            warnings.append("Generic/robotic phrasing detected - consider a more natural tone.")
            break

    for pat in UNSAFE_PATTERNS:
        if pat.search(stripped):
            flags.append("potential_sensitive_content")
            warnings.append("Reply mentions sensitive wording - review carefully before use.")
            break

    similar = False
    similarity_score = 0.0
    best_match = None
    if recent_replies:
        similar, similarity_score, best_match = similarity.is_similar(stripped, recent_replies)
        if similar:
            flags.append("similar_wording")
            warnings.append("Similar to a recent reply. Consider generating a more original response.")

    # Compute a simple writing-quality score.
    score = _compute_score(flags)

    passes = not any(f in {"empty_reply", "too_short", "potential_sensitive_content"} for f in flags)
    return {
        "flags": flags,
        "warnings": warnings,
        "similar": similar,
        "similarity_score": round(similarity_score, 4),
        "best_match": best_match,
        "score": score,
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


def _has_grammar_issue(text: str) -> bool:
    """Very light heuristic: double spaces, or repeated 'is is', 'and and', etc."""
    lower = text.lower()
    double_words = re.findall(r"\b(\w{2,})\s+\1\b", lower)
    return bool(double_words) or "  " in text


def _is_unclear(text: str) -> bool:
    """Very light heuristic for unclear wording (too many very short words)."""
    words = text.split()
    if len(words) < 5:
        return False
    short_ratio = sum(1 for w in words if len(w) <= 2) / len(words)
    return short_ratio > 0.5


def _compute_score(flags: list[str]) -> str:
    """Return a simple writing-quality score.

    This is explicitly a heuristic aid, NOT a scientifically validated metric.
    """
    severity = {
        "empty_reply": 4,
        "too_short": 3,
        "excessive_length": 1,
        "potential_sensitive_content": 4,
        "grammar_issue": 2,
        "unclear_wording": 1,
        "robotic_language": 1,
        "duplicate_wording": 1,
        "excessive_punctuation": 1,
        "excessive_emojis": 1,
        "similar_wording": 1,
    }
    total = sum(severity.get(f, 0) for f in flags)
    if total >= 4:
        return "Needs Improvement"
    if total >= 2:
        return "Good"
    return "Excellent"


def apply_flags_to_reply(reply: str, verdict: dict) -> dict:
    """Summarize the check result for API consumers."""
    return {
        "reply": reply,
        "flags": verdict["flags"],
        "warnings": verdict["warnings"],
        "similar": verdict["similar"],
        "similarity_score": verdict["similarity_score"],
        "score": verdict["score"],
        "passes": verdict["passes"],
    }