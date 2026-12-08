"""Step 7: practice MCQs and quiz scoring."""
import json

from modules.ai_engine import LLMProvider, generate_json
from utils.config import MAX_MCQS, MIN_MCQS
from utils.validators import validate_mcqs


def build_quiz_prompt(concepts: dict, language: str) -> str:
    slim = [{k: c.get(k) for k in ("term", "english_definition", "example")} for c in concepts["concepts"]]
    return f"""Write {MIN_MCQS}-{MAX_MCQS} conceptual multiple-choice questions for first-year students.
Use ONLY the concepts below. Test understanding, not memorised wording.
Each question has exactly 4 different options and exactly one correct answer.
"correct_index" is 0, 1, 2 or 3. Vary the position of the correct answer.
Explain the answer in English and in {language} (keep technical English terms in English).

Return ONE JSON object:
{{"questions": [{{"question": "...", "options": ["A", "B", "C", "D"], "correct_index": 0,
  "explanation_en": "...", "explanation_native": "...", "translation_confidence": "high | medium | low"}}]}}

CONCEPTS: {json.dumps(slim, ensure_ascii=False)}"""


def generate_quiz(provider: LLMProvider, concepts: dict, language: str) -> tuple[list, list]:
    raw = generate_json(provider, build_quiz_prompt(concepts, language))
    questions, warnings = validate_mcqs(raw, language, MAX_MCQS)
    if len(questions) < MIN_MCQS:
        warnings.append(f"Only {len(questions)} valid questions were produced (target {MIN_MCQS}).")
    return questions, warnings


def score_quiz(questions: list, answers: dict) -> tuple[int, list]:
    """
    answers maps question number -> chosen option text (or None if skipped).
    Returns (score, per-question results).
    """
    score, results = 0, []
    for i, q in enumerate(questions):
        chosen = answers.get(i)
        correct = q["options"][q["correct_index"]]
        is_right = chosen == correct
        score += is_right
        results.append({"chosen": chosen, "correct": correct, "is_right": is_right})
    return score, results
