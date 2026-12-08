# 🎓 Vernacard AI
**Multilingual lecture voice notes → bilingual flashcards, revision sheets and quizzes**

## Project overview
Vernacard AI is a Streamlit web app that takes an English technical lecture (pasted text, a TXT file or an audio recording) and produces study materials in English **plus** the student's own language: Telugu, Hindi, Tamil, Kannada, Malayalam (or simple English).

## Problem statement
Students who studied in vernacular-medium schools often struggle in English-medium engineering colleges. Lectures are fast and full of technical vocabulary. Vernacard AI keeps the English technical terms (which they must learn for exams) but explains them in the language they think in.

## Features
| Feature | Details |
|---|---|
| Input | Paste text, upload TXT (UTF-8), upload MP3/WAV/M4A audio |
| Transcription | Whisper via Groq (free tier), OpenAI, or local `faster-whisper`; low-confidence audio becomes `[unclear audio at mm:ss]` instead of guessed words |
| Cleaning | Rule-based removal of fillers (um, uh, you know) and stutters; formulas/numbers untouched; every change shown to the user |
| Concepts | Terms, definitions, formulas + variables, examples, relationships — each must quote the lecture |
| Flashcards | 10–15 bilingual cards in a one-card-at-a-time study mode (Reveal Answer, Previous/Next, I Know / Need Revision, progress), exported as Anki CSV (Front, Back, Tags) |
| Revision sheet | Printable PDF with correctly shaped Indian scripts, plus an HTML version |
| Quiz | 5–10 MCQs; answers hidden until submit; score + bilingual explanations |
| Pronunciation | gTTS audio (Indian English accent) with a written guide as fallback |
| Safe failure | Grounding checks, script checks, formula verification flags, clear setup messages |

## Architecture and workflow
```
Input (text / TXT / audio)
   │  modules/transcription.py      Whisper; unclear segments → markers
   ▼
modules/transcript_processor.py     clean + quality check (empty/short/too unclear → stop)
   ▼
modules/concept_extractor.py        LLM call 1: concepts + bilingual explanations (JSON)
   ▼
utils/validators.py                 grounding: reject invented concepts, flag doubtful ones
   ▼
modules/flashcard_generator.py      LLM call 2: flashcards → validated → Anki CSV
modules/quiz_generator.py           LLM call 3: MCQs → validated → scored in UI
modules/pdf_generator.py            ReportLab PDF (Noto fonts + HarfBuzz shaping) + HTML
modules/pronunciation.py            gTTS audio or written guide
```
`modules/pipeline.py` runs these steps in order; `app.py` is only the user interface.
`modules/ai_engine.py` hides the LLM behind a small `LLMProvider` class, so another provider can be added by writing one class.

**Only 3 LLM calls per lecture** — fast and friendly to free-tier limits.

## Technology stack
Python 3.11+ (tested on 3.12) · Streamlit · Google Gen AI SDK (`google-genai`, Gemini) · Whisper (Groq/OpenAI API or faster-whisper) · Pandas · ReportLab + uharfbuzz · Noto fonts (SIL OFL) · gTTS · python-dotenv · pytest

## Installation (Windows)
1. Install **Python 3.12** from python.org — tick *"Add python.exe to PATH"*.
2. Install **Git** from git-scm.com.
3. Open **Command Prompt**:
```bat
git clone https://github.com/YOUR_USERNAME/vernacard-ai.git
cd vernacard-ai
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
```
(If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.)

## API key configuration
1. Gemini (required, free): https://aistudio.google.com/apikey
2. Groq (optional, for audio, free tier): https://console.groq.com/keys
3. Copy the example file and edit it:
```bat
copy .env.example .env
notepad .env
```
`.env` is listed in `.gitignore`, so it is never uploaded to GitHub.
To change the Gemini model, set `GEMINI_MODEL` (default `gemini-3.5-flash`). If Google retires that model, put the current Flash model name from https://ai.google.dev/gemini-api/docs/models here.

## Run locally
```bat
streamlit run app.py
```
Opens at http://localhost:8501.

## How to use
1. **Lecture Input** — choose your language and subject, then paste text / upload TXT / upload audio (or click *Load sample Python lecture*). Click **Generate Study Materials**.
2. Compare the original and cleaned transcript; read any warnings.
3. **Flashcards** — read the front, press **Reveal Answer**, then mark it **I Know** or **Need Revision** (it moves to the next card). Use Previous/Next to move freely; the progress bar counts known and revision cards. Download the Anki CSV below.
4. **Revision Sheet** — download the PDF (or HTML → browser *Print → Save as PDF*).
5. **Practice Quiz** — answer, submit, see your score and explanations.
6. **Pronunciation** — pick a term, read the guide, press play.

**Importing into Anki:** File → Import → select CSV → separator *Comma* → tick *Allow HTML in fields* → map fields Front / Back / Tags.

## Testing
```bat
python -m pytest -v
```
82 tests cover text and TXT input, cleaning, empty/short/unclear input, transcription safety, concept grounding, flashcard and MCQ validation, malformed JSON, missing API keys, CSV and PDF export for every language, pronunciation fallback, flashcard navigation and answer visibility, and the Streamlit UI (via Streamlit's `AppTest`). Tests use a `FakeProvider` test double, so they need no API key and cost nothing. See `docs/test_results.txt` for the recorded run.

## Limitations (honest)
- **Live API calls to Gemini, Groq and gTTS were not verified by the developer environment that built this project** (those domains were blocked there). The SDK calls match the installed `google-genai` 3.8.0 signatures, and all logic around them is tested with a fake provider. Run one real lecture after adding your key.
- Translation quality depends on Gemini. The app flags low-confidence or wrong-script text but cannot prove a translation is correct; a human should check flagged items.
- The grounding check compares words, so a correct paraphrase may sometimes be flagged *Needs review* (safe direction: over-warning, not under-warning).
- Whisper on code-mixed speech (e.g. Telugu + English) can be imperfect; unclear parts are marked, not guessed.
- Hosted Whisper APIs accept files up to 25 MB (≈ 25 min of MP3); split long lectures.
- gTTS uses Google Translate's public TTS endpoint: free but unofficial, needs internet and can be rate-limited. The written guide always works.
- Free-tier API limits apply.
- In the browser, Indian scripts use the device's fonts plus Google Fonts. Modern Windows, Android, iOS and macOS all include them; a machine with no Indian-script fonts and no access to Google Fonts may show detached vowel signs. The PDF is unaffected because it embeds its own fonts.

## Safe failure example
Input: a recording where the lecturer's voice drops out for a few seconds.
1. Whisper returns that segment with low confidence (`avg_logprob < -1.0`).
2. `transcription.py` replaces it with `[unclear audio at 03:12]` — the guessed words are **not** used.
3. `transcript_processor.py` warns: *"1 part(s) of the lecture were unclear..."*. If more than 30% of sentences are unclear, it **stops** and asks for a better recording.
4. The prompt tells Gemini never to fill gaps; it lists them under *missing_or_unclear*.
5. If Gemini still returns a concept like "polymorphism" that never appears in the lecture, `validators.py` **rejects** it and the UI lists it under *Rejected concepts*.
6. A formula not found in the lecture is printed with **[VERIFY MANUALLY]**.

## Deployment (Streamlit Community Cloud)
1. Push the repo to GitHub (see below). Confirm `.env` is **not** in the repo.
2. Go to https://share.streamlit.io → sign in with GitHub → **Create app**.
3. Choose your repository, branch `main`, main file `app.py`.
4. **Advanced settings** → Python version **3.12** → **Secrets**: paste the contents of `.streamlit/secrets.toml.example` with your real keys.
5. Click **Deploy**. First build takes a few minutes.
6. Test it: load the sample lecture → Generate → download CSV and PDF → take the quiz.
7. To change keys later: App menu → Settings → Secrets.

The app reads keys from environment variables first, then `st.secrets` (`utils/config.py`), so the same code works locally and in the cloud.

## Publishing to GitHub
```bat
git init
git add .
git status        & REM check .env is NOT listed
git commit -m "Vernacard AI: bilingual lecture study agent"
git branch -M main
git remote add origin https://github.com/YOUR_USERNAME/vernacard-ai.git
git push -u origin main
```
(Create the empty repo on github.com first, without a README.)

## Project structure
```
app.py                     Streamlit UI (5 tabs)
modules/ai_engine.py       LLM provider interface, Gemini, JSON parsing + retry
modules/transcription.py   Whisper (Groq / OpenAI / local) + unclear-segment markers
modules/transcript_processor.py  TXT reading, cleaning, input quality checks
modules/concept_extractor.py     prompt + call for concepts/bilingual explanations
modules/flashcard_generator.py   flashcards + Anki CSV
modules/quiz_generator.py        MCQs + scoring
modules/flashcard_study.py       flashcard study-session logic (navigation, reveal, marking)
modules/pdf_generator.py         PDF (Unicode, shaped) + HTML revision sheet
modules/pronunciation.py         gTTS + written guide
modules/pipeline.py              runs the whole workflow
utils/config.py            settings, languages, limits
utils/validators.py        all LLM output checks and grounding
fonts/                     Noto fonts (SIL Open Font License, see OFL.txt)
tests/                     82 pytest tests
sample_data/python_lecture.txt
docs/                      demo script, interview prep, test results
```
