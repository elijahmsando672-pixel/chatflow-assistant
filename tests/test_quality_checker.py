"""Tests for the reply quality checker scoring and new flag detections."""
from backend.services.reply_checker import check_reply


def test_excellent_score_for_clean_reply():
    verdict = check_reply(
        "Thanks for reaching out! I've checked the tracking and your package is on the way.",
        [],
    )
    assert verdict["score"] == "Excellent"
    assert verdict["passes"] is True


def test_good_score_for_short_reply():
    verdict = check_reply("Great!", [])
    assert verdict["score"] == "Good"
    assert "too_short" in verdict["flags"]


def test_needs_improvement_for_empty():
    verdict = check_reply("", [])
    assert verdict["score"] == "Needs Improvement"
    assert "empty_reply" in verdict["flags"]


def test_needs_improvement_for_sensitive_content():
    verdict = check_reply("Please share your password so I can verify your account.", [])
    assert verdict["score"] == "Needs Improvement"
    assert "potential_sensitive_content" in verdict["flags"]


def test_excessive_punctuation_detected():
    verdict = check_reply("This is great!!! Really!!!", [])
    assert "excessive_punctuation" in verdict["flags"]


def test_duplicate_wording_detected():
    verdict = check_reply("We need to talk about this. We need to talk about this.", [])
    assert "duplicate_wording" in verdict["flags"]


def test_similar_wording_flag():
    verdict = check_reply("Glad you had a nice time!", ["Glad you had a nice time."])
    assert "similar_wording" in verdict["flags"]
    assert "Similar to a recent reply" in " ".join(verdict["warnings"])


def test_repeated_word_flag():
    verdict = check_reply("I think think this is the right choice.", [])
    assert "grammar_issue" in verdict["flags"]


def test_emojis_excessive():
    verdict = check_reply("That's amazing 😂😂😂😂😂😂😂", [])
    assert "excessive_emojis" in verdict["flags"]


def test_robotic_phrase_detected():
    verdict = check_reply("I hope this message finds you well. Please let me know your thoughts.", [])
    assert "robotic_language" in verdict["flags"]


def test_long_reply_flagged():
    verdict = check_reply("x" * 2001, [])
    assert "excessive_length" in verdict["flags"]