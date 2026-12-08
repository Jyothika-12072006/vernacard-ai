"""
Audio -> text using Whisper.

Providers (set TRANSCRIPTION_PROVIDER):
  groq   - Whisper large-v3 hosted by Groq (free tier, needs GROQ_API_KEY)  [default]
  openai - OpenAI whisper-1 (paid, needs OPENAI_API_KEY)
  local  - faster-whisper on your own computer (free, offline, `pip install faster-whisper`)

SAFE FAILURE: Whisper reports how confident it is about each segment.
Segments that are probably silence/noise or low confidence are NOT kept as
guessed words. They are replaced with a visible "[unclear audio at mm:ss]"
marker so the AI never builds study material on invented words.
"""
from dataclasses import dataclass, field

import requests

from utils.config import get_setting

SUPPORTED_FORMATS = {"mp3", "wav", "m4a"}
MAX_UPLOAD_MB = 25  # hosted Whisper APIs reject larger files

API_SETTINGS = {
    "groq": ("https://api.groq.com/openai/v1/audio/transcriptions",
             "GROQ_API_KEY", "whisper-large-v3"),
    "openai": ("https://api.openai.com/v1/audio/transcriptions",
               "OPENAI_API_KEY", "whisper-1"),
}

# Whisper confidence thresholds (from Whisper's own defaults)
NO_SPEECH_LIMIT = 0.6     # above this, the segment is probably not speech
LOGPROB_LIMIT = -1.0      # below this, the words are low confidence


class TranscriptionError(Exception):
    """Transcription failed; the message is safe to show to the student."""


@dataclass
class TranscriptionResult:
    text: str
    provider: str
    unclear_segments: list = field(default_factory=list)


def _timestamp(seconds: float) -> str:
    seconds = int(seconds or 0)
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def build_text_from_segments(segments: list) -> tuple[str, list]:
    """Join segments, replacing unclear ones with a marker instead of guessing."""
    parts, unclear = [], []
    for seg in segments:
        no_speech = seg.get("no_speech_prob", 0.0)
        logprob = seg.get("avg_logprob", 0.0)
        text = (seg.get("text") or "").strip()
        if no_speech > NO_SPEECH_LIMIT or logprob < LOGPROB_LIMIT:
            marker = f"[unclear audio at {_timestamp(seg.get('start'))}]"
            parts.append(marker)
            unclear.append(f"{marker} (Whisper heard: '{text}')" if text else marker)
        elif text:
            parts.append(text)
    return " ".join(parts), unclear


def _transcribe_with_api(provider: str, audio: bytes, filename: str) -> TranscriptionResult:
    url, key_name, default_model = API_SETTINGS[provider]
    api_key = get_setting(key_name)
    if not api_key:
        raise TranscriptionError(
            f"Audio transcription needs `{key_name}`. Add it to your .env file "
            f"(or Streamlit secrets), or paste the lecture text instead."
        )
    try:
        response = requests.post(
            url,
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": (filename, audio)},
            data={
                "model": get_setting("WHISPER_MODEL", default_model),
                "response_format": "verbose_json",  # includes confidence per segment
                "temperature": "0",
            },
            timeout=300,
        )
    except requests.RequestException as exc:
        raise TranscriptionError(f"Could not reach the {provider} transcription service: {exc}")
    if response.status_code != 200:
        raise TranscriptionError(
            f"{provider} transcription failed (HTTP {response.status_code}): {response.text[:300]}")
    data = response.json()
    segments = data.get("segments")
    if segments:
        text, unclear = build_text_from_segments(segments)
    else:
        text, unclear = (data.get("text") or "").strip(), []
    return TranscriptionResult(text=text, provider=provider, unclear_segments=unclear)


def _transcribe_locally(audio: bytes, filename: str) -> TranscriptionResult:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise TranscriptionError(
            "Local transcription needs faster-whisper: run `pip install faster-whisper`, "
            "or set TRANSCRIPTION_PROVIDER=groq.")
    import os
    import tempfile
    suffix = "." + filename.rsplit(".", 1)[-1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        tmp.write(audio)
        path = tmp.name
    try:
        model = WhisperModel(get_setting("WHISPER_MODEL", "small"), compute_type="int8")
        segments, _info = model.transcribe(path, temperature=0)
        seg_dicts = [{"text": s.text, "start": s.start, "avg_logprob": s.avg_logprob,
                      "no_speech_prob": s.no_speech_prob} for s in segments]
    finally:
        os.remove(path)
    text, unclear = build_text_from_segments(seg_dicts)
    return TranscriptionResult(text=text, provider="local", unclear_segments=unclear)


def transcribe_audio(audio: bytes, filename: str) -> TranscriptionResult:
    """Validate the file, then send it to the configured provider."""
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in SUPPORTED_FORMATS:
        raise TranscriptionError(f"Unsupported audio format '.{extension}'. Use MP3, WAV or M4A.")
    if not audio:
        raise TranscriptionError("The audio file is empty.")
    if len(audio) > MAX_UPLOAD_MB * 1024 * 1024:
        raise TranscriptionError(f"Audio is larger than {MAX_UPLOAD_MB} MB. Split it into parts.")

    provider = get_setting("TRANSCRIPTION_PROVIDER", "groq").lower()
    if provider in API_SETTINGS:
        result = _transcribe_with_api(provider, audio, filename)
    elif provider == "local":
        result = _transcribe_locally(audio, filename)
    else:
        raise TranscriptionError(f"Unknown TRANSCRIPTION_PROVIDER '{provider}'. Use groq, openai or local.")

    if not result.text.strip() or result.text.replace("[unclear audio at", "").count(" ") < 3:
        raise TranscriptionError("No clear speech was detected in this audio. Nothing was generated.")
    return result
