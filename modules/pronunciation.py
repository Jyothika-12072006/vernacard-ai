"""
Step 9: pronunciation of technical English terms.

Primary: gTTS (free Google Translate text-to-speech, needs internet).
We use the Indian English accent (tld="co.in") because it is familiar to
our users. Fallback: a written pronunciation guide, so the feature still
works offline or if gTTS is blocked.
"""
import io
import re


def text_to_speech(term: str) -> tuple[bytes | None, str | None]:
    """Return (mp3_bytes, None) on success or (None, error_message) on failure."""
    if not term or not term.strip():
        return None, "No term given."
    try:
        from gtts import gTTS
        buffer = io.BytesIO()
        gTTS(text=term.strip(), lang="en", tld="co.in", slow=True).write_to_fp(buffer)
        return buffer.getvalue(), None
    except Exception as exc:  # no internet, service blocked, rate limit...
        return None, f"Audio pronunciation is unavailable right now ({type(exc).__name__})."


def simple_syllables(term: str) -> str:
    """
    Very rough offline syllable split, used ONLY when the AI did not give a
    pronunciation guide: break after a vowel group that is followed by
    one consonant and another vowel. 'iteration' -> 'i-te-ra-tion'.
    """
    words = []
    for word in term.split():
        words.append(re.sub(r"([aeiouy]+)(?=[^aeiouy\W][aeiouy])", r"\1-", word, flags=re.IGNORECASE))
    return " ".join(words)


def pronunciation_guide(concept: dict) -> str:
    guide = str(concept.get("pronunciation_guide") or "").strip()
    return guide or f"{simple_syllables(concept.get('term', ''))} (approximate)"
