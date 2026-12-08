"""
Validation and grounding checks for everything the LLM returns.

The LLM is treated as an *untrusted* source. Before anything reaches the
student we check that:
  * required fields exist and are non-empty,
  * every concept actually appears in the lecture (grounding),
  * formulas can be found in the lecture, otherwise they are flagged,
  * native-language text is really written in the chosen script,
  * MCQs have exactly four distinct options and a valid answer.
Items that fail are either REJECTED (removed and reported) or FLAGGED
(kept, but marked "needs review" so the student sees a warning).
"""
import re

from utils.config import LANGUAGES


class ValidationError(Exception):
    """Raised when LLM output is too broken to use at all."""


# ---------------------------------------------------------------- helpers
def normalize(text: str) -> str:
    """Lowercase, replace punctuation with spaces, collapse whitespace."""
    text = re.sub(r"[^\w\s]", " ", str(text).lower())
    return re.sub(r"\s+", " ", text).strip()


def compact(text: str) -> str:
    """Lowercase and remove ALL whitespace. Used to compare formulas."""
    return re.sub(r"\s+", "", str(text).lower())


def is_grounded(snippet: str, transcript: str, threshold: float = 0.6) -> bool:
    """
    True if `snippet` is supported by the transcript.
    Exact (normalized) match wins; otherwise at least `threshold` of the
    snippet's words must appear in the transcript.
    """
    s, t = normalize(snippet), normalize(transcript)
    if not s:
        return False
    if s in t:
        return True
    words = s.split()
    transcript_words = set(t.split())
    overlap = sum(1 for w in words if w in transcript_words) / len(words)
    return overlap >= threshold


def script_ratio(text: str, language: str) -> float:
    """Fraction of letters in `text` that belong to the language's script."""
    block = LANGUAGES.get(language, {}).get("range")
    letters = [c for c in str(text) if c.isalpha()]
    if block is None or not letters:
        return 1.0 if block is None else 0.0
    low, high = block
    return sum(1 for c in letters if low <= ord(c) <= high) / len(letters)


def is_in_language(text: str, language: str, min_ratio: float = 0.2) -> bool:
    """Native text may contain English technical terms, so 20% is enough."""
    return script_ratio(text, language) >= min_ratio


def _text(item: dict, key: str) -> str:
    value = item.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def _flag(item: dict, reason: str) -> None:
    item["needs_review"] = True
    item.setdefault("review_reasons", []).append(reason)


def _check_native(item: dict, key: str, language: str) -> None:
    """Flag native text that is missing, in the wrong script or low-confidence."""
    if language == "English":
        return
    native = _text(item, key)
    if not native:
        _flag(item, f"{language} explanation missing")
    elif not is_in_language(native, language):
        _flag(item, f"Explanation is not written in {language} script")
    if str(item.get("translation_confidence", "")).lower() != "high":
        _flag(item, "AI was not fully confident about the translation")


# ------------------------------------------------------- concept output
def validate_concepts(data: dict, transcript: str, language: str) -> dict:
    """Validate concept-extraction JSON and add grounding flags."""
    if not isinstance(data, dict):
        raise ValidationError("Concept output is not a JSON object.")
    concepts = data.get("concepts")
    if not isinstance(concepts, list) or not concepts:
        raise ValidationError("The AI returned no concepts for this lecture.")

    kept, rejected = [], []
    for item in concepts:
        if not isinstance(item, dict) or not _text(item, "term") \
                or not _text(item, "english_definition"):
            rejected.append({"term": str(item)[:60], "reason": "missing term or definition"})
            continue
        item["needs_review"] = False
        item["review_reasons"] = []
        term_ok = is_grounded(item["term"], transcript, threshold=1.0)
        evidence_ok = is_grounded(_text(item, "evidence_quote"), transcript)
        if not term_ok and not evidence_ok:
            # Nothing in the lecture supports it -> likely invented. Reject.
            rejected.append({"term": item["term"], "reason": "not found in the lecture"})
            continue
        if not evidence_ok:
            _flag(item, "Supporting quote not found in lecture")
        if str(item.get("confidence", "")).lower() == "low":
            _flag(item, "AI marked this concept as low confidence")
        _check_native(item, "native_explanation", language)
        kept.append(item)

    if not kept:
        raise ValidationError("None of the AI's concepts could be found in the lecture.")

    formulas = []
    for f in data.get("formulas") or []:
        if not isinstance(f, dict) or not _text(f, "expression"):
            continue
        f["needs_verification"] = False
        f["review_reasons"] = []
        in_lecture = compact(f["expression"]) in compact(transcript)
        if not in_lecture and not is_grounded(_text(f, "evidence_quote"), transcript):
            f["needs_verification"] = True
            f["review_reasons"].append("Formula not found in lecture - verify manually")
        if not f.get("variables"):
            f["needs_verification"] = True
            f["review_reasons"].append("Variables were not explained")
        if f.get("uncertain"):
            f["needs_verification"] = True
            f["review_reasons"].append("AI could not fully understand this formula")
        formulas.append(f)

    return {
        "lecture_title": _text(data, "lecture_title") or "Untitled Lecture",
        "concepts": kept,
        "rejected_concepts": rejected,
        "formulas": formulas,
        "relationships": [r for r in data.get("relationships") or []
                          if isinstance(r, dict) and r.get("from") and r.get("to")],
        "summary_en": _text(data, "summary_en"),
        "summary_native": _text(data, "summary_native"),
        "missing_or_unclear": [str(x) for x in data.get("missing_or_unclear") or [] if x],
    }


# ---------------------------------------------------------- flashcards
def validate_flashcards(data: dict, language: str, max_cards: int = 15) -> tuple[list, list]:
    """Return (valid_cards, warnings). Invalid or duplicate cards are dropped."""
    cards = data.get("flashcards") if isinstance(data, dict) else None
    if not isinstance(cards, list) or not cards:
        raise ValidationError("The AI returned no flashcards.")
    valid, warnings, seen = [], [], set()
    for card in cards:
        if not isinstance(card, dict) or not _text(card, "front") or not _text(card, "back_en"):
            warnings.append("Dropped a flashcard with a missing front or English back.")
            continue
        key = normalize(card["front"])
        if key in seen:
            warnings.append(f"Dropped duplicate flashcard: {card['front']}")
            continue
        seen.add(key)
        card["needs_review"], card["review_reasons"] = False, []
        _check_native(card, "back_native", language)
        valid.append(card)
    return valid[:max_cards], warnings


# ----------------------------------------------------------------- MCQs
def validate_mcqs(data: dict, language: str, max_questions: int = 10) -> tuple[list, list]:
    """Each MCQ needs a question, 4 distinct options and a correct index 0-3."""
    questions = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(questions, list) or not questions:
        raise ValidationError("The AI returned no quiz questions.")
    valid, warnings = [], []
    for n, q in enumerate(questions, start=1):
        if not isinstance(q, dict) or not _text(q, "question"):
            warnings.append(f"Question {n} dropped: no question text.")
            continue
        options = q.get("options")
        if not isinstance(options, list) or len(options) != 4 \
                or any(not str(o).strip() for o in options) \
                or len({normalize(o) for o in options}) != 4:
            warnings.append(f"Question {n} dropped: needs exactly 4 different options.")
            continue
        answer = q.get("correct_index")
        if not isinstance(answer, int) or not 0 <= answer <= 3:
            warnings.append(f"Question {n} dropped: invalid correct answer.")
            continue
        q["options"] = [str(o).strip() for o in options]
        q["needs_review"], q["review_reasons"] = False, []
        _check_native(q, "explanation_native", language)
        valid.append(q)
    return valid[:max_questions], warnings
