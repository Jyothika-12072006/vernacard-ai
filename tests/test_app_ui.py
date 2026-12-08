"""
UI tests using Streamlit's official AppTest harness (runs app.py headlessly).
Gemini is replaced by FakeProvider so no API calls are made.
"""
from streamlit.testing.v1 import AppTest

import modules.ai_engine as ai_engine
from tests.conftest import SAMPLE_LECTURE, FakeProvider


def start_app():
    at = AppTest.from_file("../app.py", default_timeout=30)
    at.run()
    return at


def test_missing_key_shows_setup_instructions(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "")
    at = start_app()
    at.text_area(key="pasted").set_value(SAMPLE_LECTURE)
    at.button[1].click().run()                       # "Generate Study Materials"
    assert not at.exception
    assert any("Setup needed" in e.value for e in at.error)
    assert any("aistudio.google.com" in m.value for m in at.markdown)


def test_empty_input_asks_for_valid_input(monkeypatch):
    monkeypatch.setattr(ai_engine, "get_provider", lambda: FakeProvider([]))
    at = start_app()
    at.button[1].click().run()
    assert any("empty" in e.value for e in at.error)


def test_full_flow_generates_materials(generated_app):
    at = generated_app
    assert any("Study materials ready" in s.value for s in at.success)
    labels = [b.label for b in at.get("download_button")]
    assert any("Anki CSV" in l for l in labels) and any("PDF" in l for l in labels)


def test_quiz_hides_answers_until_submit(generated_app):
    at = generated_app
    assert len(at.metric) == 0                        # no score before submitting
    assert not any("Correct answer" in m.value for m in at.markdown)
    at.radio(key="q0").set_value("A")                 # correct answer for Q1
    at.radio(key="q1").set_value("A")                 # wrong (correct is B)
    at.button(key="FormSubmitter:quiz-Submit answers").click().run()
    assert at.metric[0].value == "1 / 5"
