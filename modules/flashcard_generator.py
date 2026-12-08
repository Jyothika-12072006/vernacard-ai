"""
Step 6: bilingual flashcards, plus Anki-compatible CSV export.
Flashcards are generated FROM the validated concepts (not the raw lecture),
so they inherit the grounding checks.
"""
import csv
import html
import json
import re

import pandas as pd

from modules.ai_engine import LLMProvider, generate_json
from utils.config import MAX_FLASHCARDS, MIN_FLASHCARDS
from utils.validators import validate_flashcards


def build_flashcard_prompt(concepts: dict, language: str) -> str:
    slim = [{k: c.get(k) for k in ("term", "english_definition", "native_explanation", "example")}
            for c in concepts["concepts"]]
    formulas = [{k: f.get(k) for k in ("expression", "explanation_en")} for f in concepts["formulas"]]
    return f"""Create {MIN_FLASHCARDS}-{MAX_FLASHCARDS} study flashcards for a first-year student.
Use ONLY the concepts and formulas below. Do not add new facts.
Front: a technical English term OR a short conceptual question.
Back: accurate English explanation + explanation in {language} (keep technical English
terms in English inside the {language} sentence) + a short example where useful.
Set translation_confidence to "low" if unsure about the {language} wording.

Return ONE JSON object:
{{"flashcards": [{{"front": "...", "back_en": "...", "back_native": "...",
  "example": "... or empty", "translation_confidence": "high | medium | low"}}]}}

CONCEPTS: {json.dumps(slim, ensure_ascii=False)}
FORMULAS: {json.dumps(formulas, ensure_ascii=False)}"""


def generate_flashcards(provider: LLMProvider, concepts: dict, language: str) -> tuple[list, list]:
    raw = generate_json(provider, build_flashcard_prompt(concepts, language))
    cards, warnings = validate_flashcards(raw, language, MAX_FLASHCARDS)
    if len(cards) < MIN_FLASHCARDS:
        # We do NOT pad with made-up cards; we just tell the student.
        warnings.append(f"Only {len(cards)} reliable flashcards could be made "
                        f"(target {MIN_FLASHCARDS}). The lecture may be short.")
    return cards, warnings


def _make_tag(text: str) -> str:
    """Anki tags cannot contain spaces."""
    return re.sub(r"[^\w-]+", "_", text.strip().lower()).strip("_") or "general"


def flashcards_to_anki_csv(cards: list, subject: str, language: str) -> bytes:
    """
    Build a UTF-8 CSV with columns Front, Back, Tags.
    Anki renders HTML, so the back uses <br> line breaks; card text is
    HTML-escaped first. The csv module quotes every field, so commas,
    quotes and new lines inside text are safe.
    """
    rows = []
    for card in cards:
        back = [f"<b>English:</b> {html.escape(card['back_en'])}"]
        if card.get("back_native") and language != "English":
            back.append(f"<b>{language}:</b> {html.escape(card['back_native'])}")
        if card.get("example"):
            back.append(f"<i>Example:</i> {html.escape(card['example'])}")
        tags = ["vernacard", _make_tag(subject), _make_tag(language)]
        if card.get("needs_review"):
            tags.append("needs_review")
        rows.append({"Front": card["front"], "Back": "<br><br>".join(back), "Tags": " ".join(tags)})
    df = pd.DataFrame(rows, columns=["Front", "Back", "Tags"])
    return df.to_csv(index=False, quoting=csv.QUOTE_ALL).encode("utf-8")
