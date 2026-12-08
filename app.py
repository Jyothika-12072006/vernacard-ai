"""
Vernacard AI - Streamlit user interface.

This file only handles the UI. All logic lives in modules/ and utils/.
Run with:  streamlit run app.py
"""
import html

import pandas as pd
import streamlit as st

from modules.ai_engine import AIEngineError, MissingAPIKeyError, get_provider
from modules.flashcard_generator import flashcards_to_anki_csv
from modules import flashcard_study as study
from modules.pdf_generator import FontSetupError, build_revision_html, build_revision_pdf
from modules.pipeline import run_pipeline
from modules.pronunciation import pronunciation_guide, text_to_speech
from modules.quiz_generator import score_quiz
from modules.transcript_processor import InputError, read_text_file
from modules.transcription import TranscriptionError, transcribe_audio
from utils.config import LANGUAGES, PROJECT_ROOT, get_setting
from utils.validators import ValidationError

st.set_page_config(page_title="Vernacard AI", page_icon="🎓", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&family=Noto+Sans+Telugu&family=Noto+Sans+Devanagari&family=Noto+Sans+Tamil&family=Noto+Sans+Kannada&family=Noto+Sans+Malayalam&display=swap');
html, body, [class*="css"] { font-family: 'Inter', 'Noto Sans Telugu', 'Noto Sans Devanagari',
  'Noto Sans Tamil', 'Noto Sans Kannada', 'Noto Sans Malayalam', sans-serif; }
.hero { background: linear-gradient(135deg, #4338CA 0%, #6366F1 100%); color: white;
  padding: 1.6rem 2rem; border-radius: 16px; margin-bottom: 1rem; }
.hero h1 { color: white; margin: 0; font-size: 2.1rem; }
.hero p { margin: .3rem 0 0 0; opacity: .92; }
.study-card { max-width: 680px; margin: .5rem auto 1rem auto; background: white;
  border: 1px solid #E0E7FF; border-radius: 20px; padding: 1.6rem 1.8rem; min-height: 260px;
  box-shadow: 0 8px 24px rgba(67,56,202,.10); display: flex; flex-direction: column; }
.study-card .top { display: flex; justify-content: space-between; align-items: center;
  flex-wrap: wrap; gap: 6px; color: #64748B; font-size: .85rem; font-weight: 600; }
.study-card .front { flex: 1; display: flex; align-items: center; justify-content: center;
  text-align: center; font-size: 1.6rem; font-weight: 700; color: #312E81;
  padding: 1.4rem 0; line-height: 1.4; overflow-wrap: anywhere; }
.study-card .hint { text-align: center; color: #94A3B8; font-size: .9rem; }
.study-card .answer { border-top: 2px dashed #E0E7FF; padding-top: 1rem; }
.study-card .block { background: #F8FAFC; border-radius: 12px; padding: .8rem 1rem; margin-bottom: .7rem; }
.study-card .block.native { background: #EEF2FF; }
.study-card .label { font-weight: 700; color: #4338CA; font-size: .75rem;
  text-transform: uppercase; letter-spacing: .05em; margin-bottom: .25rem; }
.study-card .block p { margin: 0; font-size: 1.05rem; line-height: 1.75; color: #1E293B; }
.study-card .example { color: #475569; font-size: .95rem; }
.chip { border-radius: 999px; padding: 2px 10px; font-size: .75rem; font-weight: 600; }
.chip.known { background: #DCFCE7; color: #166534; }
.chip.revision { background: #FFE4E6; color: #9F1239; }
@media (max-width: 640px) {
  .study-card { padding: 1.1rem; min-height: 220px; }
  .study-card .front { font-size: 1.25rem; }
}
.badge { display: inline-block; background: #FEF3C7; color: #92400E; border-radius: 999px;
  padding: 2px 10px; font-size: .75rem; font-weight: 600; margin-left: 6px; }
</style>""", unsafe_allow_html=True)

esc = html.escape
state = st.session_state
state.setdefault("results", None)
state.setdefault("quiz_submitted", False)


@st.cache_data(show_spinner=False)
def cached_speech(term: str):
    return text_to_speech(term)


def review_badge(item: dict) -> str:
    if not item.get("needs_review"):
        return ""
    reasons = "; ".join(item.get("review_reasons", []))
    return f'<span class="badge" title="{esc(reasons)}">⚠ Needs review</span>'



st.markdown('<div class="hero"><h1>🎓 Vernacard AI</h1><p>Turn English lectures into bilingual '
            'flashcards, revision sheets and quizzes — in Telugu, Hindi, Tamil, Kannada, '
            'Malayalam or English.</p></div>', unsafe_allow_html=True)

tabs = st.tabs(["📝 Lecture Input", "🗂️ Flashcards", "📄 Revision Sheet",
                "✅ Practice Quiz", "🔊 Pronunciation"])

# ================================================================ TAB 1
with tabs[0]:
    col1, col2 = st.columns(2)
    language = col1.selectbox("Your primary language", list(LANGUAGES.keys()))
    subject = col2.text_input("Subject", placeholder="e.g. Python Programming")

    source = st.radio("Lecture source", ["Paste text", "Upload TXT", "Upload audio"], horizontal=True)
    lecture_text, audio_file = "", None
    if source == "Paste text":
        if st.button("Load sample Python lecture"):
            state["pasted"] = (PROJECT_ROOT / "sample_data" / "python_lecture.txt").read_text("utf-8")
        lecture_text = st.text_area("Lecture transcript", key="pasted", height=220,
                                    placeholder="Paste the lecture transcript here...")
    elif source == "Upload TXT":
        txt = st.file_uploader("Upload a .txt transcript", type=["txt"])
        if txt:
            try:
                lecture_text = read_text_file(txt.getvalue())
                st.caption(f"Loaded {len(lecture_text.split())} words from {txt.name}")
            except InputError as exc:
                st.error(str(exc))
    else:
        audio_file = st.file_uploader("Upload lecture audio (MP3, WAV, M4A · max 25 MB)",
                                      type=["mp3", "wav", "m4a"])
        if audio_file:
            st.audio(audio_file)

    if st.button("✨ Generate Study Materials", type="primary", use_container_width=True):
        try:
            llm = get_provider()  # fails early with setup instructions if no key
            if audio_file:
                with st.spinner("Transcribing audio with Whisper..."):
                    result = transcribe_audio(audio_file.getvalue(), audio_file.name)
                lecture_text = result.text
                for segment in result.unclear_segments:
                    st.warning(f"Unclear audio not used as words: {segment}")
            bar = st.progress(0.0, text="Starting...")
            state["results"] = run_pipeline(llm, lecture_text, language, subject,
                                            progress=lambda f, msg: bar.progress(f, text=msg))
            state["quiz_submitted"] = False
            study.reset_study(state)  # new deck -> start at card 1
            st.success("Study materials ready! Open the other tabs. 👆")
        except MissingAPIKeyError as exc:
            st.error("🔑 Setup needed")
            st.markdown(str(exc))
        except (InputError, TranscriptionError) as exc:
            st.error(f"⚠️ {exc}")
        except ValidationError as exc:
            st.error(f"The AI output did not pass our reliability checks, so nothing was generated: {exc}")
        except AIEngineError as exc:
            st.error(f"AI service problem: {exc}. Please try again in a minute.")

    results = state["results"]
    if results:
        st.subheader("Transcript")
        for warning in results["warnings"]:
            st.warning(warning)
        left, right = st.columns(2)
        left.text_area("Original", results["transcript"].original, height=220, disabled=True)
        right.text_area("Cleaned", results["transcript"].cleaned, height=220, disabled=True)
        with st.expander("What the cleaner changed"):
            for change in results["transcript"].changes or ["No changes were needed."]:
                st.write("•", change)

        concepts = results["concepts"]
        st.subheader(f"Concepts found: {len(concepts['concepts'])}")
        flagged = [c for c in concepts["concepts"] if c.get("needs_review")]
        if flagged:
            st.warning(f"⚠ {len(flagged)} concept(s) need review: "
                       + ", ".join(c["term"] for c in flagged))
        if concepts["rejected_concepts"]:
            with st.expander(f"🚫 {len(concepts['rejected_concepts'])} AI concept(s) rejected "
                             "(not found in lecture)"):
                for r in concepts["rejected_concepts"]:
                    st.write(f"• **{r['term']}** — {r['reason']}")
        if concepts["missing_or_unclear"]:
            with st.expander("❓ Missing or unclear in the lecture"):
                for item in concepts["missing_or_unclear"]:
                    st.write("•", item)
        if concepts["relationships"]:
            with st.expander("🔗 How the concepts connect"):
                for r in concepts["relationships"]:
                    st.write(f"• **{r['from']}** → **{r['to']}**: {r.get('relation', '')}")

# ================================================================ TAB 2
with tabs[1]:
    if not results:
        st.info("Generate study materials in the Lecture Input tab first.")
    elif not results["flashcards"]:
        st.warning("No reliable flashcards could be generated for this lecture.")
    else:
        cards, language = results["flashcards"], results["language"]
        total = len(cards)
        study.ensure_study_state(state, total)
        index, revealed = state["card_index"], state["card_revealed"]
        card = cards[index]
        lang_code = study.LANG_CODES.get(language, "en")

        known, revision = study.count_status(state)
        st.progress((index + 1) / total, text=f"Card {index + 1} of {total}  ·  "
                    f"✅ {known} known  ·  🔁 {revision} need revision")

        status = state["card_status"].get(index)
        chip = {study.KNOWN: '<span class="chip known">✓ Known</span>',
                study.REVISION: '<span class="chip revision">↻ Needs revision</span>'}.get(status, "")

        if revealed:
            native = ""
            if language != "English" and card.get("back_native"):
                native = (f'<div class="block native"><div class="label">{esc(language)}</div>'
                          f'<p lang="{lang_code}">{esc(card["back_native"])}</p></div>')
            example = (f'<div class="example"><b>Example:</b> {esc(card["example"])}</div>'
                       if card.get("example") else "")
            body = (f'<div class="answer"><div class="block"><div class="label">English</div>'
                    f'<p lang="en">{esc(card["back_en"])}</p></div>{native}{example}</div>')
        else:
            # Front only: the answer is not even sent to the browser yet
            body = '<div class="hint">Think of the answer, then press Reveal Answer.</div>'

        st.markdown(
            f'<div class="study-card"><div class="top"><span>Card {index + 1} of {total}</span>'
            f'<span>{chip}{review_badge(card)}</span></div>'
            f'<div class="front" lang="en">{esc(card["front"])}</div>{body}</div>',
            unsafe_allow_html=True)

        left, middle, right = st.columns([1, 2, 1])
        left.button("◀ Previous", key="fc_prev", width="stretch",
                    disabled=index == 0, on_click=study.go_previous, args=(state,))
        right.button("Next ▶", key="fc_next", width="stretch",
                     disabled=index == total - 1, on_click=study.go_next, args=(state, total))
        if not revealed:
            middle.button("👁 Reveal Answer", key="fc_reveal", type="primary", width="stretch",
                          on_click=study.reveal, args=(state,))
        else:
            know_col, revise_col = middle.columns(2)
            know_col.button("✅ I Know", key="fc_know", type="primary", width="stretch",
                            on_click=study.mark_card, args=(state, study.KNOWN, total))
            revise_col.button("🔁 Need Revision", key="fc_revise", width="stretch",
                              on_click=study.mark_card, args=(state, study.REVISION, total))

        if known + revision == total:
            st.success(f"Deck complete! You know {known} of {total} cards. "
                       + ("Go back to the 🔁 cards for revision." if revision else "Great work!"))
        if st.button("↺ Restart deck", key="fc_restart"):
            study.reset_study(state)
            st.rerun()

        st.divider()
        st.download_button("⬇️ Download Anki CSV",
                           flashcards_to_anki_csv(cards, results["subject"], language),
                           file_name="vernacard_flashcards.csv", mime="text/csv",
                           type="primary")
        st.caption("Anki: File → Import → choose the CSV → Fields separated by Comma → "
                   "tick 'Allow HTML in fields' → map columns to Front, Back, Tags.")

# ================================================================ TAB 3
with tabs[2]:
    if not results:
        st.info("Generate study materials in the Lecture Input tab first.")
    else:
        concepts = results["concepts"]
        st.subheader(concepts["lecture_title"])
        st.markdown(f"**Quick summary:** {concepts['summary_en']}")
        if results["language"] != "English":
            st.markdown(concepts["summary_native"])
        table = pd.DataFrame([{
            "Term": c["term"] + (" ⚠" if c.get("needs_review") else ""),
            "English": c["english_definition"],
            results["language"]: c.get("native_explanation", ""),
        } for c in concepts["concepts"]])
        st.dataframe(table, use_container_width=True, hide_index=True)
        if concepts["formulas"]:
            st.markdown("**Formulas**")
            for f in concepts["formulas"]:
                st.code(f["expression"], language=None)
                st.caption(f.get("explanation_en", ""))
                if f.get("needs_verification"):
                    st.warning("⚠ Verify manually: " + "; ".join(f["review_reasons"]))

        col_pdf, col_html = st.columns(2)
        try:
            pdf = build_revision_pdf(concepts, results["subject"], results["language"])
            col_pdf.download_button("⬇️ Download PDF revision sheet", pdf,
                                    file_name="vernacard_revision.pdf",
                                    mime="application/pdf", type="primary")
        except FontSetupError as exc:
            col_pdf.error(f"PDF unavailable: {exc}")
        col_html.download_button(
            "⬇️ Download HTML version (print from browser)",
            build_revision_html(concepts, results["subject"], results["language"]).encode("utf-8"),
            file_name="vernacard_revision.html", mime="text/html")

# ================================================================ TAB 4
with tabs[3]:
    if not results:
        st.info("Generate study materials in the Lecture Input tab first.")
    elif not results["questions"]:
        st.warning("No valid quiz questions could be generated for this lecture.")
    else:
        questions = results["questions"]
        if not state["quiz_submitted"]:
            with st.form("quiz"):
                for i, q in enumerate(questions):
                    st.markdown(f"**Q{i + 1}. {q['question']}**")
                    st.radio("Choose one", q["options"], index=None, key=f"q{i}",
                             label_visibility="collapsed")
                if st.form_submit_button("Submit answers", type="primary"):
                    state["quiz_submitted"] = True
                    st.rerun()
        else:
            answers = {i: state.get(f"q{i}") for i in range(len(questions))}
            score, details = score_quiz(questions, answers)
            st.metric("Your score", f"{score} / {len(questions)}")
            for i, (q, d) in enumerate(zip(questions, details)):
                icon = "✅" if d["is_right"] else "❌"
                with st.container(border=True):
                    st.markdown(f"{icon} **Q{i + 1}. {q['question']}**")
                    st.write(f"Your answer: {d['chosen'] or '— (skipped)'}")
                    st.write(f"Correct answer: **{d['correct']}**")
                    st.caption(q.get("explanation_en", ""))
                    if results["language"] != "English":
                        st.caption(q.get("explanation_native", ""))
                    if q.get("needs_review"):
                        st.caption("⚠ Translation needs review")
            if st.button("🔄 Retake quiz"):
                state["quiz_submitted"] = False
                for i in range(len(questions)):
                    state.pop(f"q{i}", None)
                st.rerun()

# ================================================================ TAB 5
with tabs[4]:
    if not results:
        st.info("Generate study materials in the Lecture Input tab first.")
    else:
        concepts = results["concepts"]["concepts"]
        term = st.selectbox("Choose a technical term", [c["term"] for c in concepts])
        concept = next(c for c in concepts if c["term"] == term)
        st.markdown(f"### {term}")
        st.markdown(f"**Say it like:** `{pronunciation_guide(concept)}`")
        st.caption(concept["english_definition"])
        if st.button("🔊 Play pronunciation"):
            with st.spinner("Generating audio..."):
                audio, error = cached_speech(term)
            if audio:
                st.audio(audio, format="audio/mp3")
            else:
                st.warning(f"{error} Use the written guide above instead.")
