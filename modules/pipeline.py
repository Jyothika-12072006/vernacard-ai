"""
The whole AI workflow in one readable function.

    text -> clean -> concepts (+ bilingual explanations) -> flashcards -> MCQs

Kept separate from app.py so it can be tested without Streamlit, and so the
UI code only deals with the UI. Only 3 LLM calls are made per lecture.
"""
from modules.concept_extractor import extract_concepts
from modules.flashcard_generator import generate_flashcards
from modules.quiz_generator import generate_quiz
from modules.transcript_processor import clean_transcript


def run_pipeline(provider, raw_text: str, language: str, subject: str, progress=None) -> dict:
    """Run every step. `progress(fraction, message)` is optional UI feedback."""
    report = progress or (lambda fraction, message: None)

    report(0.10, "Cleaning transcript...")
    cleaned = clean_transcript(raw_text)  # raises InputError for unusable input

    report(0.25, "Extracting technical concepts and writing bilingual explanations...")
    concepts = extract_concepts(provider, cleaned.cleaned, language, subject)

    report(0.55, "Creating flashcards...")
    flashcards, card_warnings = generate_flashcards(provider, concepts, language)

    report(0.80, "Writing practice quiz...")
    questions, quiz_warnings = generate_quiz(provider, concepts, language)

    report(1.0, "Done!")
    return {
        "language": language,
        "subject": subject,
        "transcript": cleaned,
        "concepts": concepts,
        "flashcards": flashcards,
        "questions": questions,
        "warnings": cleaned.warnings + card_warnings + quiz_warnings,
    }
