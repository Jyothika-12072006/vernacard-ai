"""
Reading text input and cleaning transcripts.

Cleaning is deliberately RULE-BASED (regular expressions), not AI-based:
it is predictable, testable, and it can never invent content. Every change
is recorded in a change log that the student can see, so nothing meaningful
is removed silently. Numbers, symbols and formulas are never touched.
"""
import re
from dataclasses import dataclass, field

from utils.config import MAX_TRANSCRIPT_CHARS, MIN_TRANSCRIPT_WORDS

# Spoken fillers only. "like", "so", "actually" are NOT removed because they
# often carry meaning ("a list is like an array").
FILLER_PATTERN = re.compile(r"\b(?:u+m+|u+h+|e+r+m+|h+m+|you know)\b,?\s*", re.IGNORECASE)
# The same alphabetic word repeated: "the the list" -> "the list"
REPEAT_PATTERN = re.compile(r"\b([A-Za-z]+)(?:\s+\1\b)+", re.IGNORECASE)
UNCLEAR_PATTERN = re.compile(r"\[(?:inaudible|unclear|crosstalk)[^\]]*\]", re.IGNORECASE)


class InputError(Exception):
    """Input is missing or unusable. The message is shown to the student."""


@dataclass
class CleanResult:
    original: str
    cleaned: str
    changes: list = field(default_factory=list)   # what the cleaner changed
    warnings: list = field(default_factory=list)  # quality concerns


def read_text_file(data: bytes) -> str:
    """Decode an uploaded TXT file. UTF-8 first (supports Indian scripts)."""
    if not data:
        raise InputError("The uploaded TXT file is empty.")
    for encoding in ("utf-8-sig", "utf-16"):
        try:
            text = data.decode(encoding)
            if "\x00" not in text:
                return text
        except UnicodeDecodeError:
            continue
    raise InputError("Could not read the TXT file. Please save it with UTF-8 encoding.")


def clean_transcript(text: str) -> CleanResult:
    """Remove fillers, stutters and messy spacing; log every change."""
    original = text or ""
    changes = []

    fillers = FILLER_PATTERN.findall(original)
    cleaned = FILLER_PATTERN.sub("", original)
    if fillers:
        found = sorted({f.strip(" ,").lower() for f in fillers})
        changes.append(f"Removed {len(fillers)} filler word(s): {', '.join(found)}")

    repeats = [m.group(0) for m in REPEAT_PATTERN.finditer(cleaned)]
    cleaned = REPEAT_PATTERN.sub(r"\1", cleaned)
    if repeats:
        changes.append(f"Merged {len(repeats)} repeated word(s): " + "; ".join(repeats[:5]))

    before = cleaned
    cleaned = re.sub(r"[ \t]+", " ", cleaned)            # many spaces -> one
    cleaned = re.sub(r" +([,.;:?!])", r"\1", cleaned)    # no space before punctuation
    cleaned = re.sub(r"\n\s*\n+", "\n\n", cleaned)       # keep paragraphs, drop blank runs
    cleaned = "\n".join(line.strip() for line in cleaned.splitlines()).strip()
    if cleaned != before.strip():
        changes.append("Fixed spacing and blank lines")

    return CleanResult(original=original, cleaned=cleaned, changes=changes,
                       warnings=assess_transcript(cleaned))


def assess_transcript(text: str) -> list:
    """
    Check whether the transcript is reliable enough. Raises InputError for
    unusable input; returns warnings for usable-but-imperfect input.
    """
    if not text or not text.strip():
        raise InputError("The transcript is empty. Paste lecture text, upload a TXT file or upload audio.")
    words = UNCLEAR_PATTERN.sub(" ", text).split()
    if len(words) < MIN_TRANSCRIPT_WORDS:
        raise InputError(
            f"The transcript has only {len(words)} clear words. At least {MIN_TRANSCRIPT_WORDS} "
            "are needed to create reliable study materials.")
    if len(text) > MAX_TRANSCRIPT_CHARS:
        raise InputError(
            f"The transcript is too long ({len(text):,} characters). Please split it into "
            f"parts under {MAX_TRANSCRIPT_CHARS:,} characters.")

    warnings = []
    unclear = UNCLEAR_PATTERN.findall(text)  # also matches "[unclear audio at mm:ss]"
    if unclear:
        sentences = max(1, len(re.findall(r"[.!?]", text)))
        if len(unclear) / sentences > 0.3:
            raise InputError(
                f"{len(unclear)} parts of this transcript are marked unclear. That is too much "
                "missing content to build trustworthy study materials. Please use a clearer recording.")
        warnings.append(f"{len(unclear)} part(s) of the lecture were unclear. "
                        "Concepts from those parts were not invented; check them with your notes.")
    return warnings
