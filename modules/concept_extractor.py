"""
Steps 4 + 5 of the workflow: extract technical concepts AND write their
bilingual explanations in ONE LLM call (fewer calls = faster + free-tier friendly).

The prompt forces grounding: every concept needs an `evidence_quote` copied
from the lecture, which `validators.validate_concepts` then checks.
"""
import json

from modules.ai_engine import LLMProvider, generate_json
from utils.validators import validate_concepts

CONCEPT_SCHEMA = {
    "lecture_title": "short title based on the lecture",
    "concepts": [{
        "term": "technical English term exactly as used in the lecture",
        "english_definition": "1-2 sentence definition based ONLY on the lecture",
        "native_explanation": "simple explanation in the target language; keep English technical terms unchanged",
        "example": "short example from the lecture, or empty string",
        "evidence_quote": "short exact quote from the lecture that supports this concept",
        "confidence": "high | medium | low",
        "translation_confidence": "high | medium | low",
        "pronunciation_guide": "simple respelling, e.g. 'IT-er-AY-shun'",
    }],
    "formulas": [{
        "expression": "formula exactly as stated in the lecture",
        "variables": [{"symbol": "x", "meaning": "what it means"}],
        "explanation_en": "what the formula computes",
        "explanation_native": "same in the target language",
        "evidence_quote": "exact quote from the lecture",
        "uncertain": False,
    }],
    "relationships": [{"from": "term A", "to": "term B", "relation": "how they are related"}],
    "summary_en": "5-7 sentence quick revision summary",
    "summary_native": "same summary in the target language",
    "missing_or_unclear": ["anything unclear, incomplete or [unclear] in the lecture"],
}


def build_concept_prompt(transcript: str, language: str, subject: str) -> str:
    native_rule = ("Write native fields in simple English." if language == "English" else
                   f"Write native fields in {language} using {language} script. Keep technical "
                   "English terms (e.g. 'variable', 'list') in English inside the sentence.")
    return f"""You are a careful university teaching assistant helping first-year students
who studied in {language}-medium schools understand an English lecture on {subject or 'a technical subject'}.

STRICT RULES:
- Use ONLY information in the lecture below. Do NOT add outside definitions, formulas or facts.
- If the lecture does not define something clearly, set "confidence" to "low" and mention it in "missing_or_unclear".
- Never guess words marked [inaudible] or [unclear ...]. List them in "missing_or_unclear".
- Copy formulas exactly as said. If a formula is unclear, set "uncertain": true.
- "evidence_quote" must be copied word-for-word from the lecture.
- Extract 8-15 important concepts.
- {native_rule}
- Set "translation_confidence" honestly: "low" if a term has no good {language} equivalent.

Return ONE JSON object with exactly this structure:
{json.dumps(CONCEPT_SCHEMA, indent=2)}

LECTURE TRANSCRIPT:
\"\"\"
{transcript}
\"\"\""""


def extract_concepts(provider: LLMProvider, transcript: str, language: str, subject: str) -> dict:
    """Call the LLM and return validated, grounding-checked concepts."""
    raw = generate_json(provider, build_concept_prompt(transcript, language, subject))
    return validate_concepts(raw, transcript, language)
