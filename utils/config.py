"""
Central configuration for Vernacard AI.

Settings are read in this order:
  1. Environment variables (loaded from a local .env file by python-dotenv)
  2. Streamlit secrets (used on Streamlit Community Cloud)
  3. A default value
This means the same code works on a laptop and in the cloud.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # reads .env if it exists; does nothing otherwise

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FONTS_DIR = PROJECT_ROOT / "fonts"


def get_setting(name: str, default: str = "") -> str:
    """Return a setting from env vars, then Streamlit secrets, then the default."""
    value = os.getenv(name)
    if value:
        return value.strip()
    try:
        import streamlit as st
        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:
        # No secrets.toml file, or not running inside Streamlit. That's fine.
        pass
    return default


# Every supported language: its Unicode block (to check the AI really wrote
# in that script) and the Noto font file used in the PDF.
LANGUAGES = {
    "Telugu":    {"range": (0x0C00, 0x0C7F), "font": "NotoSansTelugu-Regular.ttf"},
    "Hindi":     {"range": (0x0900, 0x097F), "font": "NotoSansDevanagari-Regular.ttf"},
    "Tamil":     {"range": (0x0B80, 0x0BFF), "font": "NotoSansTamil-Regular.ttf"},
    "Kannada":   {"range": (0x0C80, 0x0CFF), "font": "NotoSansKannada-Regular.ttf"},
    "Malayalam": {"range": (0x0D00, 0x0D7F), "font": "NotoSansMalayalam-Regular.ttf"},
    "English":   {"range": None,             "font": None},
}

# Limits that keep the study materials useful and the API usage small.
MIN_FLASHCARDS, MAX_FLASHCARDS = 10, 15
MIN_MCQS, MAX_MCQS = 5, 10
MIN_TRANSCRIPT_WORDS = 40
MAX_TRANSCRIPT_CHARS = 60_000   # roughly a 90-minute lecture
