"""Tests for the interactive Flashcards tab: navigation and answer visibility."""
from modules import flashcard_study as study


# ---------------------------------------------------------- pure logic
def new_state(total=3, index=0):
    state = {}
    study.reset_study(state)
    state["card_index"] = index
    return state


def test_reset_starts_at_first_card_face_down():
    state = new_state(index=2)
    study.reset_study(state)
    assert state == {"card_index": 0, "card_revealed": False, "card_status": {}}


def test_previous_on_first_card_does_nothing():
    state = new_state(index=0)
    study.go_previous(state)
    assert state["card_index"] == 0


def test_next_on_last_card_does_nothing():
    state = new_state(index=2)
    study.go_next(state, total=3)
    assert state["card_index"] == 2


def test_moving_hides_the_answer_again():
    state = new_state(index=1)
    study.reveal(state)
    study.go_next(state, total=3)
    assert state["card_index"] == 2 and state["card_revealed"] is False
    study.reveal(state)
    study.go_previous(state)
    assert state["card_index"] == 1 and state["card_revealed"] is False


def test_mark_saves_status_and_advances():
    state = new_state()
    study.reveal(state)
    study.mark_card(state, study.KNOWN, total=3)
    assert state["card_status"] == {0: "known"} and state["card_index"] == 1


def test_mark_on_last_card_stays_on_last_card():
    state = new_state(index=2)
    study.reveal(state)
    study.mark_card(state, study.REVISION, total=3)
    assert state["card_index"] == 2 and state["card_status"] == {2: "revision"}


def test_marking_again_overwrites_old_status():
    state = new_state()
    study.mark_card(state, study.REVISION, total=3)
    study.go_previous(state)
    study.mark_card(state, study.KNOWN, total=3)
    assert study.count_status(state) == (1, 0)


def test_ensure_state_clamps_index_when_deck_is_smaller():
    state = new_state(index=9)
    study.ensure_study_state(state, total=4)
    assert state["card_index"] == 3


def test_ensure_state_creates_missing_keys():
    state = {}
    study.ensure_study_state(state, total=5)
    assert state["card_index"] == 0 and state["card_revealed"] is False


# ---------------------------------------------------------- Streamlit UI
def page_html(at) -> str:
    return " ".join(m.value for m in at.markdown)


def test_first_card_shows_front_only(generated_app):
    at = generated_app
    html = page_html(at)
    assert "Card 1 of 12" in html and "What is concept 0?" in html
    assert "Explanation 0." not in html and "వివరణ 0." not in html   # answer hidden
    assert at.button(key="fc_prev").disabled          # first card: no Previous
    assert not at.button(key="fc_next").disabled
    assert not any(b.key in ("fc_know", "fc_revise") for b in at.button)


def test_reveal_shows_english_and_telugu(generated_app):
    at = generated_app
    at.button(key="fc_reveal").click().run()
    html = page_html(at)
    assert "Explanation 0." in html and "వివరణ 0." in html
    assert 'lang="te"' in html                         # correct script hint for browser
    assert not any(b.key == "fc_reveal" for b in at.button)
    assert at.button(key="fc_know") and at.button(key="fc_revise")


def test_i_know_marks_card_and_moves_on_face_down(generated_app):
    at = generated_app
    at.button(key="fc_reveal").click().run()
    at.button(key="fc_know").click().run()
    html = page_html(at)
    assert "Card 2 of 12" in html and "Explanation 1." not in html
    assert any("1 known" in p.text for p in at.get("progress"))


def test_navigation_to_last_card_and_back(generated_app):
    at = generated_app
    for _ in range(11):
        at.button(key="fc_next").click().run()
    assert "Card 12 of 12" in page_html(at)
    assert at.button(key="fc_next").disabled           # last card: no Next
    at.button(key="fc_prev").click().run()
    assert "Card 11 of 12" in page_html(at)


def test_need_revision_on_last_card(generated_app):
    at = generated_app
    for _ in range(11):
        at.button(key="fc_next").click().run()
    at.button(key="fc_reveal").click().run()
    at.button(key="fc_revise").click().run()
    assert "Card 12 of 12" in page_html(at)
    assert "Needs revision" in page_html(at)
    assert not at.exception
