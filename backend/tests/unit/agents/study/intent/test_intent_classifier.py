"""Regression coverage for study-mode detection (Phase 2 Module 1): each of
the 7 required study modes (Explain/Simplify/Compare/Examples/Key Points/
Short Notes/Revision Notes) must be reachable via deterministic keyword
classification, and the redistributed SUMMARIZE keywords must land on their
new owner, not the old one."""

import pytest

from agents.study.intent.intent_classifier import IntentClassifier
from domain.entities.intent import Intent


class TestEachStudyModeIsDetectable:
    """One representative real-world phrasing per required mode - proves
    the classifier can actually reach every mode a user might ask for."""

    @pytest.mark.parametrize(
        ("question", "expected_intent"),
        [
            ("Explain the concept of federalism.", Intent.EXPLAIN),
            ("Simplify the concept of judicial review for me.", Intent.SIMPLIFY),
            ("Compare the Lok Sabha and the Rajya Sabha.", Intent.COMPARE),
            ("Give me some examples of Fundamental Rights.", Intent.EXAMPLE),
            ("What are the key points of the Directive Principles?", Intent.KEY_POINTS),
            ("Give me short notes on the Preamble.", Intent.SHORT_NOTES),
            ("Give me revision notes on the Union Executive.", Intent.REVISION_NOTES),
        ],
    )
    def test_representative_phrasing_reaches_the_expected_mode(self, question, expected_intent):
        prediction = IntentClassifier().classify_with_confidence(question)

        assert prediction.intent == expected_intent
        assert prediction.confidence > 0.0


class TestSimplifyKeywords:
    @pytest.mark.parametrize(
        "question",
        [
            "Can you simplify this explanation?",
            "Explain this in simple words.",
            "Explain the Preamble in simple terms.",
            "Break this down in layman's terms.",
        ],
    )
    def test_matches(self, question):
        assert IntentClassifier().classify(question) == Intent.SIMPLIFY


class TestKeyPointsKeywords:
    @pytest.mark.parametrize(
        "question",
        [
            "List the key points of the Fundamental Duties.",
            "What are the main points of Article 21?",
            "Give me the highlights of the 42nd Amendment.",
            "Outline the powers of the President.",
            "Enumerate the features of a federal constitution.",
        ],
    )
    def test_matches(self, question):
        assert IntentClassifier().classify(question) == Intent.KEY_POINTS


class TestShortNotesKeywords:
    @pytest.mark.parametrize(
        "question",
        [
            "Write short notes on the Election Commission.",
            "Give me brief notes on Panchayati Raj.",
            "I need quick notes on the Finance Commission.",
            "Explain the Governor's role in brief.",
        ],
    )
    def test_matches(self, question):
        assert IntentClassifier().classify(question) == Intent.SHORT_NOTES


class TestRevisionNotesKeywords:
    @pytest.mark.parametrize(
        "question",
        [
            "Give me revision notes on the Supreme Court.",
            "I need exam notes on Fundamental Rights.",
            "Help me revise the chapter on Parliament.",
            "Quick revision on the Directive Principles please.",
        ],
    )
    def test_matches(self, question):
        assert IntentClassifier().classify(question) == Intent.REVISION_NOTES


class TestRedistributedSummarizeKeywordsLandOnTheirNewOwner:
    """"key points"/"outline"/"enumerate" used to be SUMMARIZE triggers;
    they now belong exclusively to KEY_POINTS - a regression guard against
    the two intents silently re-colliding on the same phrase."""

    @pytest.mark.parametrize("question", ["key points", "outline the chapter", "enumerate the rights"])
    def test_moved_keywords_no_longer_trigger_summarize(self, question):
        assert IntentClassifier().classify(question) != Intent.SUMMARIZE

    def test_in_brief_now_triggers_short_notes_not_summarize(self):
        assert IntentClassifier().classify("describe this in brief") == Intent.SHORT_NOTES

    def test_summarize_still_works_for_its_remaining_keywords(self):
        assert IntentClassifier().classify("Summarize this chapter.") == Intent.SUMMARIZE
        assert IntentClassifier().classify("Give me an overview of this unit.") == Intent.SUMMARIZE


class TestNoTwoStudyModesShareAWinningKeyword:
    """Every mode's distinguishing phrase must belong to exactly one
    intent - if two modes both won on the same input, whichever the dict
    happens to list first would silently mask the other."""

    def test_every_representative_keyword_is_unambiguous(self):
        classifier = IntentClassifier()
        keyword_to_intent = {
            "simplify": Intent.SIMPLIFY,
            "in simple words": Intent.SIMPLIFY,
            "key points": Intent.KEY_POINTS,
            "main points": Intent.KEY_POINTS,
            "short notes": Intent.SHORT_NOTES,
            "quick notes": Intent.SHORT_NOTES,
            "revision notes": Intent.REVISION_NOTES,
            "exam notes": Intent.REVISION_NOTES,
            "compare": Intent.COMPARE,
            "example": Intent.EXAMPLE,
            "summarize": Intent.SUMMARIZE,
            "explain": Intent.EXPLAIN,
        }
        for keyword, expected in keyword_to_intent.items():
            assert classifier.classify(keyword) == expected, keyword


class TestFallbackUnchanged:
    def test_unrecognized_question_falls_back_to_explain_with_zero_confidence(self):
        prediction = IntentClassifier().classify_with_confidence("asdkj qwoeiuqw random gibberish")

        assert prediction.intent == Intent.EXPLAIN
        assert prediction.confidence == 0.0
