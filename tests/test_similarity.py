"""Tests for similarity detection."""
from backend.services.similarity import (
    find_most_similar,
    is_similar,
    jaccard_similarity,
    normalize_text,
    sequence_similarity,
    similarity_score,
)


def test_normalize_text_removes_punctuation_and_case():
    assert normalize_text("Hello, World!") == "hello world"


def test_identical_text_high_similarity():
    assert similarity_score("How are you today?", "how are you today") == 1.0


def test_disjoint_texts_low_similarity():
    assert similarity_score("banana apple", "rocket quantum") < 0.2


def test_jaccard_identical_set_is_one():
    assert jaccard_similarity("a b c", "c b a") == 1.0


def test_jaccard_empty_both_is_one():
    assert jaccard_similarity("", " ") == 1.0


def test_sequence_similarity_in_range():
    s = sequence_similarity("the quick brown fox", "the lazy brown fox")
    assert 0.0 < s <= 1.0


def test_find_most_similar_returns_best_match():
    reply = "That sounds really great to hear!"
    recent = [
        "Completely unrelated sentence about airplanes.",
        "That sounds really great to hear!",
    ]
    score, match = find_most_similar(reply, recent)
    assert match == "That sounds really great to hear!"
    assert score > 0.8


def test_is_similar_flags_high_similarity():
    reply = "Glad you had a nice time."
    recent = ["Glad you had a nice time traveling"]
    similar, score, _ = is_similar(reply, recent)
    assert similar
    assert score >= 0.75


def test_is_similar_does_not_flag_different():
    similar, score, _ = is_similar("my dog ate my homework", ["totally unrelated thing"])
    assert not similar
    assert score < 0.75