"""
Shared test fixtures.

FakeProvider is a TEST DOUBLE: it returns pre-written JSON instead of calling
Gemini, so tests are fast, free and repeatable. It is never used by the app.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from modules.ai_engine import LLMProvider  # noqa: E402

SAMPLE_LECTURE = (ROOT / "sample_data" / "python_lecture.txt").read_text(encoding="utf-8")


class FakeProvider(LLMProvider):
    """Returns queued replies in order, and records the prompts it received."""
    name = "fake"

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def generate(self, prompt):
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        return reply if isinstance(reply, str) else json.dumps(reply, ensure_ascii=False)


def concept(term, definition, telugu, evidence, **extra):
    item = {"term": term, "english_definition": definition, "native_explanation": telugu,
            "example": "", "evidence_quote": evidence, "confidence": "high",
            "translation_confidence": "high", "pronunciation_guide": ""}
    item.update(extra)
    return item


GOOD_CONCEPTS = {
    "lecture_title": "Python Lists and Loops",
    "concepts": [
        concept("list", "An ordered collection of items created with square brackets.",
                "list అనేది క్రమంలో ఉండే అంశాల సమాహారం.", "a list in Python is an ordered collection of items",
                example="marks = [78, 91, 65]", pronunciation_guide="LIST"),
        concept("mutable", "Items can be changed after the list is created.",
                "mutable అంటే list సృష్టించిన తర్వాత కూడా మార్చవచ్చు.", "Lists are mutable"),
        concept("indexing", "Positions in a list start at zero.",
                "indexing సున్నా నుండి మొదలవుతుంది.", "Indexing starts at zero in Python"),
        concept("iteration", "Each repetition of a loop.",
                "loop యొక్క ప్రతి పునరావృతాన్ని iteration అంటారు.", "Each repetition of the loop is called an iteration"),
    ],
    "formulas": [{
        "expression": "len(marks) - 1",
        "variables": [{"symbol": "len(marks)", "meaning": "number of items"}],
        "explanation_en": "Index of the last element.", "explanation_native": "చివరి అంశం యొక్క index.",
        "evidence_quote": "the last element is at index len(marks) - 1", "uncertain": False}],
    "relationships": [{"from": "for loop", "to": "iteration", "relation": "a for loop runs one iteration per item"}],
    "summary_en": "Lists are ordered and mutable; indexing starts at zero.",
    "summary_native": "Lists క్రమంలో ఉంటాయి మరియు మార్చవచ్చు.",
    "missing_or_unclear": ["One part of the while loop explanation was inaudible."],
}


def make_cards(n):
    return {"flashcards": [{"front": f"What is concept {i}?", "back_en": f"Explanation {i}.",
                            "back_native": f"వివరణ {i}.", "example": "", "translation_confidence": "high"}
                           for i in range(n)]}


def make_questions(n):
    return {"questions": [{"question": f"Question {i}?", "options": ["A", "B", "C", "D"],
                           "correct_index": i % 4, "explanation_en": "Because.",
                           "explanation_native": "ఎందుకంటే.", "translation_confidence": "high"}
                          for i in range(n)]}


@pytest.fixture
def sample_lecture():
    return SAMPLE_LECTURE


@pytest.fixture
def generated_app(monkeypatch):
    """The real app.py, run headlessly, after generating materials with FakeProvider
    (Telugu, 12 flashcards, 5 questions)."""
    import copy

    from streamlit.testing.v1 import AppTest

    import modules.ai_engine as ai_engine
    fake = FakeProvider([copy.deepcopy(GOOD_CONCEPTS), make_cards(12), make_questions(5)])
    monkeypatch.setattr(ai_engine, "get_provider", lambda: fake)
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30)
    at.run()
    at.button[0].click().run()                       # "Load sample Python lecture"
    at.selectbox[0].set_value("Telugu")
    at.text_input[0].set_value("Python")
    at.button[1].click().run()                       # "Generate Study Materials"
    assert not at.exception
    return at
