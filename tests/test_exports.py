"""Tests for CSV, PDF, HTML exports and pronunciation fallback."""
import copy
import csv
import io

import pytest
from pypdf import PdfReader

from modules import pronunciation
from modules.flashcard_generator import flashcards_to_anki_csv
from modules.pdf_generator import build_revision_html, build_revision_pdf, mixed_script_markup
from utils.validators import validate_concepts
from tests.conftest import GOOD_CONCEPTS, SAMPLE_LECTURE

TRICKY_CARDS = [
    {"front": 'What does "mutable" mean, exactly?', "back_en": "Can be changed, e.g. a, b, c.",
     "back_native": "మార్చవచ్చు; ఉదా: list.", "example": "marks[0] = 80", "needs_review": False},
    {"front": "Indexing", "back_en": "Starts at 0 <zero>.", "back_native": "సున్నా నుండి.",
     "example": "", "needs_review": True},
]


def read_csv(data: bytes):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"))))


# ---------------------------------------------------------- CSV
def test_csv_has_anki_columns_and_utf8():
    rows = read_csv(flashcards_to_anki_csv(TRICKY_CARDS, "Python Programming", "Telugu"))
    assert list(rows[0].keys()) == ["Front", "Back", "Tags"]
    assert "మార్చవచ్చు" in rows[0]["Back"]


def test_csv_escapes_commas_quotes_and_html():
    rows = read_csv(flashcards_to_anki_csv(TRICKY_CARDS, "Python", "Telugu"))
    assert rows[0]["Front"] == 'What does "mutable" mean, exactly?'   # round-trips intact
    assert "&lt;zero&gt;" in rows[1]["Back"]                           # HTML escaped for Anki
    assert len(rows) == 2


def test_csv_tags_have_no_spaces_and_mark_review():
    rows = read_csv(flashcards_to_anki_csv(TRICKY_CARDS, "Python Programming", "Telugu"))
    assert rows[0]["Tags"] == "vernacard python_programming telugu"
    assert "needs_review" in rows[1]["Tags"]


def test_csv_english_only_has_no_native_line():
    rows = read_csv(flashcards_to_anki_csv(TRICKY_CARDS, "Python", "English"))
    assert "English:" in rows[0]["Back"] and "Telugu" not in rows[0]["Back"]


# ---------------------------------------------------------- PDF
NATIVE_SAMPLES = {
    "Telugu": "list అనేది క్రమంలో ఉండే అంశాల సమాహారం.",
    "Hindi": "list वस्तुओं का क्रमबद्ध संग्रह है।",
    "Tamil": "list என்பது வரிசைப்படுத்தப்பட்ட தொகுப்பு.",
    "Kannada": "list ಎಂದರೆ ಕ್ರಮಬದ್ಧ ಸಂಗ್ರಹ.",
    "Malayalam": "list എന്നത് ക്രമീകരിച്ച ശേഖരമാണ്.",
    "English": "A list keeps items in order.",
}


def concepts_for(language):
    data = copy.deepcopy(GOOD_CONCEPTS)
    for c in data["concepts"]:
        c["native_explanation"] = NATIVE_SAMPLES[language]
    data["summary_native"] = NATIVE_SAMPLES[language]
    return validate_concepts(data, SAMPLE_LECTURE, language)


@pytest.mark.parametrize("language", list(NATIVE_SAMPLES))
def test_pdf_generated_for_every_language(language):
    pdf = build_revision_pdf(concepts_for(language), "Python", language)
    assert pdf.startswith(b"%PDF")
    reader = PdfReader(io.BytesIO(pdf))
    fonts = set()
    for page in reader.pages:
        for font in (page["/Resources"].get("/Font") or {}).values():
            fonts.add(str(font.get_object()["/BaseFont"]))
    text = "".join(page.extract_text() for page in reader.pages)
    assert "Python Lists and Loops" in text
    if language != "English":
        expected = {"Hindi": "Devanagari"}.get(language, language)
        assert any(expected in f for f in fonts), f"native font not embedded: {fonts}"


def test_pdf_shows_review_and_verify_flags():
    data = concepts_for("Telugu")
    data["concepts"][0]["needs_review"] = True
    data["formulas"][0]["needs_verification"] = True
    text = "".join(p.extract_text() for p in PdfReader(io.BytesIO(
        build_revision_pdf(data, "Python", "Telugu"))).pages)
    assert "[REVIEW]" in text and "[VERIFY MANUALLY]" in text


def test_mixed_script_markup_switches_fonts():
    markup = mixed_script_markup("list అనేది <b>", "Telugu", "VC-Telugu")
    assert '<font name="VC-Telugu">అనేది' in markup
    assert "<b>" not in markup                # user text is escaped, never treated as markup
    assert "&lt;" in markup and "b&gt;" in markup


def test_html_alternative_has_utf8_and_native_text():
    page = build_revision_html(concepts_for("Tamil"), "Python", "Tamil")
    assert '<meta charset="utf-8">' in page and NATIVE_SAMPLES["Tamil"] in page


# ---------------------------------------------------------- pronunciation
def test_pronunciation_fallback_when_tts_fails(monkeypatch):
    import gtts

    def broken(*args, **kwargs):
        raise ConnectionError("offline")
    monkeypatch.setattr(gtts, "gTTS", broken)
    audio, error = pronunciation.text_to_speech("iteration")
    assert audio is None and "unavailable" in error
    assert pronunciation.pronunciation_guide({"term": "iteration"}) == "i-te-ra-tion (approximate)"


def test_pronunciation_guide_prefers_ai_guide():
    assert pronunciation.pronunciation_guide({"term": "x", "pronunciation_guide": "EKS"}) == "EKS"
