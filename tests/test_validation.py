"""Tests for LLM-output validation, grounding, JSON parsing and API key handling."""
import copy

import pytest

from modules.ai_engine import (AIEngineError, MissingAPIKeyError, generate_json, get_provider,
                               parse_json)
from modules.quiz_generator import score_quiz
from utils.validators import (ValidationError, is_grounded, is_in_language, validate_concepts,
                              validate_flashcards, validate_mcqs)
from tests.conftest import GOOD_CONCEPTS, FakeProvider, concept, make_cards, make_questions


@pytest.fixture
def good():
    return copy.deepcopy(GOOD_CONCEPTS)


# ---------------------------------------------------------- concept grounding
def test_grounded_concepts_are_kept(good, sample_lecture):
    result = validate_concepts(good, sample_lecture, "Telugu")
    assert [c["term"] for c in result["concepts"]] == ["list", "mutable", "indexing", "iteration"]
    assert not any(c["needs_review"] for c in result["concepts"])
    assert result["rejected_concepts"] == []


def test_invented_concept_is_rejected(good, sample_lecture):
    good["concepts"].append(concept("polymorphism", "Many forms.", "అనేక రూపాలు.",
                                    "polymorphism lets objects take many forms"))
    result = validate_concepts(good, sample_lecture, "Telugu")
    assert "polymorphism" not in [c["term"] for c in result["concepts"]]
    assert result["rejected_concepts"][0]["term"] == "polymorphism"


def test_unsupported_quote_is_flagged(good, sample_lecture):
    good["concepts"][0]["evidence_quote"] = "lists were invented by Guido in 1989 at CWI"
    item = validate_concepts(good, sample_lecture, "Telugu")["concepts"][0]
    assert item["needs_review"]
    assert "Supporting quote not found in lecture" in item["review_reasons"]


def test_wrong_script_translation_is_flagged(good, sample_lecture):
    good["concepts"][0]["native_explanation"] = "यह एक सूची है"   # Hindi, but Telugu selected
    item = validate_concepts(good, sample_lecture, "Telugu")["concepts"][0]
    assert item["needs_review"]
    assert any("Telugu script" in r for r in item["review_reasons"])


def test_low_translation_confidence_is_flagged(good, sample_lecture):
    good["concepts"][1]["translation_confidence"] = "medium"
    assert validate_concepts(good, sample_lecture, "Telugu")["concepts"][1]["needs_review"]


def test_english_mode_skips_script_check(good, sample_lecture):
    good["concepts"][0]["native_explanation"] = "A list keeps items in order."
    assert not validate_concepts(good, sample_lecture, "English")["concepts"][0]["needs_review"]


def test_formula_from_lecture_is_accepted(good, sample_lecture):
    formula = validate_concepts(good, sample_lecture, "Telugu")["formulas"][0]
    assert not formula["needs_verification"]


def test_formula_not_in_lecture_is_flagged(good, sample_lecture):
    good["formulas"][0].update(expression="O(n log n)", evidence_quote="sorting takes n log n time")
    formula = validate_concepts(good, sample_lecture, "Telugu")["formulas"][0]
    assert formula["needs_verification"]


def test_uncertain_formula_is_flagged(good, sample_lecture):
    good["formulas"][0]["uncertain"] = True
    assert validate_concepts(good, sample_lecture, "Telugu")["formulas"][0]["needs_verification"]


def test_no_concepts_raises(sample_lecture):
    with pytest.raises(ValidationError):
        validate_concepts({"concepts": []}, sample_lecture, "Telugu")


def test_all_invented_concepts_raises(sample_lecture):
    data = {"concepts": [concept("blockchain", "A ledger.", "లెడ్జర్.", "blockchain is a ledger")]}
    with pytest.raises(ValidationError):
        validate_concepts(data, sample_lecture, "Telugu")


def test_helpers():
    assert is_grounded("Lists are MUTABLE!", "lists are mutable, which means")
    assert not is_grounded("quantum computing", "lists are mutable")
    assert is_in_language("list అనేది సమాహారం", "Telugu")
    assert not is_in_language("just english", "Tamil")


# ---------------------------------------------------------- flashcards
def test_flashcards_valid_and_capped():
    cards, _ = validate_flashcards(make_cards(20), "Telugu", max_cards=15)
    assert len(cards) == 15


def test_flashcards_drop_incomplete_and_duplicates():
    data = make_cards(3)
    data["flashcards"].append({"front": "", "back_en": "x"})
    data["flashcards"].append(dict(data["flashcards"][0]))
    cards, warnings = validate_flashcards(data, "Telugu")
    assert len(cards) == 3 and len(warnings) == 2


# ---------------------------------------------------------- MCQs
def test_valid_mcqs_pass():
    questions, warnings = validate_mcqs(make_questions(7), "Telugu")
    assert len(questions) == 7 and warnings == []


@pytest.mark.parametrize("change", [
    {"options": ["A", "B", "C"]},             # only 3 options
    {"options": ["A", "A", "C", "D"]},        # duplicate options
    {"correct_index": 4},                     # answer out of range
    {"correct_index": "B"},                   # answer not an index
    {"question": ""},                         # no question
])
def test_invalid_mcqs_dropped(change):
    data = make_questions(1)
    data["questions"][0].update(change)
    questions, warnings = validate_mcqs(data, "Telugu")
    assert questions == [] and len(warnings) == 1


def test_quiz_scoring():
    questions = make_questions(3)["questions"]       # correct: A, B, C
    score, details = score_quiz(questions, {0: "A", 1: "D", 2: None})
    assert score == 1
    assert [d["is_right"] for d in details] == [True, False, False]


# ---------------------------------------------------------- JSON handling
def test_parse_json_with_code_fences():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_parse_json_with_extra_text():
    assert parse_json('Sure! Here it is: {"a": 1} Hope this helps.') == {"a": 1}


@pytest.mark.parametrize("bad", ["not json at all", '{"a": 1,,}', "[1, 2]"])
def test_parse_json_malformed_raises(bad):
    with pytest.raises(AIEngineError):
        parse_json(bad)


def test_generate_json_retries_once_after_bad_json():
    provider = FakeProvider(["oops not json", '{"ok": true}'])
    assert generate_json(provider, "prompt") == {"ok": True}
    assert "not valid JSON" in provider.prompts[1]


def test_generate_json_gives_up_after_retries():
    with pytest.raises(AIEngineError):
        generate_json(FakeProvider(["bad", "still bad"]), "prompt")


# ---------------------------------------------------------- missing API key
def test_missing_gemini_key_raises_with_setup_instructions(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(MissingAPIKeyError) as error:
        get_provider()
    assert "aistudio.google.com" in str(error.value)
    assert ".env" in str(error.value)


def test_unknown_provider_raises(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "made-up")
    with pytest.raises(AIEngineError, match="Unknown"):
        get_provider()
