"""Tests for input reading, cleaning, transcription safety and the full pipeline."""
import copy

import pytest

from modules.pipeline import run_pipeline
from modules.transcript_processor import InputError, assess_transcript, clean_transcript, read_text_file
from modules.transcription import TranscriptionError, build_text_from_segments, transcribe_audio
from tests.conftest import GOOD_CONCEPTS, FakeProvider, make_cards, make_questions


# ---------------------------------------------------------- text + TXT upload
def test_pasted_text_is_cleaned(sample_lecture):
    result = clean_transcript(sample_lecture)
    assert result.original == sample_lecture
    assert len(result.cleaned) > 500


def test_txt_upload_utf8_with_telugu():
    data = "Python లో list ఒక collection.".encode("utf-8")
    assert read_text_file(data) == "Python లో list ఒక collection."


def test_txt_upload_with_bom():
    assert read_text_file("\ufeffhello".encode("utf-8")) == "hello"


def test_empty_txt_upload_rejected():
    with pytest.raises(InputError):
        read_text_file(b"")


def test_non_utf8_txt_gives_clear_error():
    with pytest.raises(InputError, match="UTF-8"):
        read_text_file(b"\xff\xfe\xfa\xfb\x00\xd8")


# ---------------------------------------------------------- cleaning
def test_cleaner_removes_fillers_and_repeats(sample_lecture):
    result = clean_transcript(sample_lecture)
    lowered = result.cleaned.lower()
    assert " um," not in lowered and "uh," not in lowered and "you know" not in lowered
    assert "the the" not in lowered
    assert any("filler" in c for c in result.changes)   # nothing removed silently
    assert any("repeated" in c for c in result.changes)


def test_cleaner_preserves_formulas_numbers_and_code(sample_lecture):
    cleaned = clean_transcript(sample_lecture).cleaned
    for must_keep in ["len(marks) - 1", "ceil((stop - start) / step)", "range(0, 10, 2)",
                      "[78, 91, 65]", "marks[0:2]", "IndexError"]:
        assert must_keep in cleaned


def test_cleaner_keeps_meaningful_words():
    text = "A list is like an array. " * 10
    assert "like" in clean_transcript(text).cleaned


# ---------------------------------------------------------- empty / unclear input
@pytest.mark.parametrize("bad", ["", "   ", "\n\n"])
def test_empty_transcript_rejected(bad):
    with pytest.raises(InputError, match="empty"):
        clean_transcript(bad)


def test_too_short_transcript_rejected():
    with pytest.raises(InputError, match="clear words"):
        assess_transcript("A list stores items. Indexing starts at zero.")


def test_mostly_inaudible_transcript_rejected():
    text = " ".join(f"Sentence number {i} about loops and lists. [inaudible]" for i in range(10))
    with pytest.raises(InputError, match="unclear"):
        assess_transcript(text)


def test_partly_unclear_transcript_gives_warning(sample_lecture):
    warnings = clean_transcript(sample_lecture).warnings
    assert any("unclear" in w for w in warnings)


# ---------------------------------------------------------- transcription safety
def test_low_confidence_audio_segments_become_markers():
    segments = [
        {"text": "A list is ordered.", "start": 0, "avg_logprob": -0.2, "no_speech_prob": 0.01},
        {"text": "mumble garbled", "start": 65, "avg_logprob": -1.6, "no_speech_prob": 0.1},
        {"text": "", "start": 70, "avg_logprob": -0.3, "no_speech_prob": 0.9},
    ]
    text, unclear = build_text_from_segments(segments)
    assert "mumble garbled" not in text          # guessed words are NOT used
    assert "[unclear audio at 01:05]" in text
    assert len(unclear) == 2


def test_unsupported_audio_format_rejected():
    with pytest.raises(TranscriptionError, match="Unsupported"):
        transcribe_audio(b"data", "lecture.ogg")


def test_missing_transcription_key_gives_instructions(monkeypatch):
    monkeypatch.setenv("TRANSCRIPTION_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "")
    with pytest.raises(TranscriptionError, match="GROQ_API_KEY"):
        transcribe_audio(b"fake-audio-bytes", "lecture.mp3")


# ---------------------------------------------------------- end-to-end pipeline
def test_full_pipeline_with_fake_provider(sample_lecture):
    provider = FakeProvider([copy.deepcopy(GOOD_CONCEPTS), make_cards(12), make_questions(6)])
    results = run_pipeline(provider, sample_lecture, "Telugu", "Python")
    assert len(results["concepts"]["concepts"]) == 4
    assert len(results["flashcards"]) == 12
    assert len(results["questions"]) == 6
    assert len(provider.prompts) == 3                       # exactly 3 LLM calls
    assert "um," not in provider.prompts[0].split("LECTURE TRANSCRIPT")[1]  # AI gets cleaned text


def test_pipeline_stops_on_empty_input_without_calling_ai():
    provider = FakeProvider([])
    with pytest.raises(InputError):
        run_pipeline(provider, "", "Hindi", "Python")
    assert provider.prompts == []
