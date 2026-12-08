"""
Study-session logic for the Flashcards tab.

These are plain functions that work on any dict-like `state`
(Streamlit's st.session_state in the app, a normal dict in tests).
Keeping the logic here means app.py only draws the screen, and the
navigation rules can be tested without starting Streamlit.

State keys used:
  card_index    - which card is showing (0-based)
  card_revealed - is the answer side visible?
  card_status   - {card_index: "known" | "revision"}
"""
KNOWN, REVISION = "known", "revision"

# HTML `lang` codes help the browser choose the right font and shaping
LANG_CODES = {"Telugu": "te", "Hindi": "hi", "Tamil": "ta",
              "Kannada": "kn", "Malayalam": "ml", "English": "en"}


def reset_study(state) -> None:
    """Start a fresh session (called when new materials are generated)."""
    state["card_index"] = 0
    state["card_revealed"] = False
    state["card_status"] = {}


def ensure_study_state(state, total: int) -> None:
    """Create missing keys and keep the index inside the deck."""
    if "card_index" not in state:
        reset_study(state)
    state["card_index"] = max(0, min(state["card_index"], total - 1))


def go_previous(state) -> None:
    """Move back one card. Does nothing on the first card."""
    if state["card_index"] > 0:
        state["card_index"] -= 1
        state["card_revealed"] = False   # new card always starts face down


def go_next(state, total: int) -> None:
    """Move forward one card. Does nothing on the last card."""
    if state["card_index"] < total - 1:
        state["card_index"] += 1
        state["card_revealed"] = False


def reveal(state) -> None:
    state["card_revealed"] = True


def mark_card(state, status: str, total: int) -> None:
    """Save "known"/"revision" for this card, then move on (unless last card)."""
    state["card_status"][state["card_index"]] = status
    go_next(state, total)


def count_status(state) -> tuple[int, int]:
    """Return (known, needs_revision) counts."""
    values = list(state["card_status"].values())
    return values.count(KNOWN), values.count(REVISION)
