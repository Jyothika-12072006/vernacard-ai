# Technical explanation & interview preparation

## How the agent works (short version — memorise this)
"Vernacard AI is a pipeline, not a multi-agent system. Input comes in as text, a TXT file or audio. Audio goes to Whisper; segments Whisper isn't confident about are replaced with an 'unclear' marker instead of guessed words. A rule-based cleaner removes fillers and stutters with regular expressions and logs every change. Then I make three Gemini calls, each returning JSON: one extracts concepts with bilingual explanations and a quote from the lecture as evidence, one makes flashcards from those validated concepts, and one makes MCQs. Every response is validated in Python before the student sees it: invented concepts are rejected, weak ones are flagged, formulas not found in the lecture are marked for manual verification, and native text is checked to really be in the chosen script. Finally the results are exported to an Anki CSV with pandas and a PDF with ReportLab, using Noto fonts and HarfBuzz shaping so Indian scripts print correctly."

## Likely questions and answers

**1. Why a pipeline instead of an "agent framework" like LangChain or CrewAI?**
The steps always happen in the same order, so a framework adds complexity without benefit. Plain functions are easier to test and debug, and I can explain every line.

**2. How do you stop the LLM from hallucinating?**
Three layers. (a) The prompt says to use only the lecture and to copy an `evidence_quote`. (b) `validators.py` checks the term or quote actually appears in the transcript — if neither does, the concept is rejected. (c) Uncertain items stay but are clearly flagged *Needs review* in the UI, CSV tags and PDF. I can't fully eliminate hallucination, but I make it visible.

**3. How does the grounding check work exactly?**
I normalise text (lowercase, remove punctuation). If the snippet is a substring of the transcript, it's grounded. Otherwise I compute the fraction of its words present in the transcript; 60% or more counts as grounded. For a term itself I require 100% of its words.

**4. Why is transcript cleaning rule-based and not done by the LLM?**
An LLM might rephrase or drop content without telling me. Regex is predictable, testable and cannot add content. I deliberately do not remove words like "like" or "so" because they can carry meaning.

**5. How do you get structured output from Gemini?**
I set `response_mime_type="application/json"` and include the exact JSON shape in the prompt. I still don't trust it: `parse_json` strips code fences, extracts the `{...}` block if there's extra text, and if parsing fails I retry once with a reminder. API errors are not retried, to save quota.

**6. How would you add another LLM provider?**
Write a class that inherits from `LLMProvider` and implements `generate(prompt) -> str`, then add a branch in `get_provider()`. No other file changes. That's the strategy/adapter pattern.

**7. How do you handle a missing API key?**
`GeminiProvider` raises `MissingAPIKeyError` containing step-by-step setup instructions; `app.py` catches it and shows them. The sidebar also shows key status on load. There's a test for this.

**8. Why did regional text look broken in PDFs at first, and how did you fix it?**
Indian scripts need *text shaping*: a consonant + virama + consonant must become one combined glyph. ReportLab only does this with the `uharfbuzz` package installed **and** `shaping=1` on the paragraph style. I also bundled Noto fonts, and because one sentence mixes English and Telugu, I wrap native-script runs in `<font>` tags. I verified by rendering the PDF to images and checking conjuncts.

**9. Why also offer HTML?**
If fonts or `uharfbuzz` are missing on some machine, the app raises `FontSetupError` instead of printing boxes, and the HTML version always works because browsers shape text themselves.

**10. How do you check the translation is in the right language?**
Each language has a Unicode block (Telugu U+0C00–0C7F, etc.). I count how many letters fall in that block; at least 20% must, since English technical terms are allowed inside the sentence. I also flag anything where the model's own `translation_confidence` isn't "high".

**11. How does Whisper tell you audio is unclear?**
With `response_format=verbose_json`, each segment has `avg_logprob` (confidence of the words) and `no_speech_prob`. I use Whisper's own default thresholds: logprob below −1.0 or no-speech above 0.6 means the segment is replaced by a timestamped marker.

**12. How is the CSV made Anki-safe?**
Pandas with `quoting=csv.QUOTE_ALL` and UTF-8, so commas, quotes and newlines inside text are safe. The Back field uses `<br>` since Anki renders HTML, and I HTML-escape the card text first. Tags can't contain spaces, so I replace them with underscores.

**13. How does the quiz avoid showing answers early?**
Questions are in an `st.form`, so nothing reruns until Submit. A `quiz_submitted` flag in `st.session_state` controls whether we show the form or the results. A UI test checks no score or answer appears before submitting.

**14. Why `st.session_state`?**
Streamlit re-runs the whole script on every interaction. Without session state, generated results would be lost when the student clicks a tab or a radio button, and the API would be called again.

**15. How did you test without spending API credits?**
A `FakeProvider` test double returns prepared JSON, including deliberately broken cases. That lets me test the whole pipeline, the validators and even the Streamlit UI (with `AppTest`) offline. 82 tests run in about ten seconds.

**15b. How does the flashcard study mode work?**
The navigation rules live in `modules/flashcard_study.py` as plain functions (`go_next`, `go_previous`, `reveal`, `mark_card`) that change three `st.session_state` keys: `card_index`, `card_revealed` and `card_status`. Buttons call them through `on_click`, so the state is updated before the page redraws. Previous/Next are disabled on the first/last card, and the functions also refuse to go out of range, so the rule is enforced twice. While the card is face down, the answer HTML is not sent to the browser at all, so it can't be peeked at by inspecting the page. Because they are plain functions, I test them with a normal dict, plus `AppTest` tests on the real page.

**16. What are the limitations?**
Translation correctness can't be proven automatically; grounding is word-based, so paraphrases can be over-flagged; gTTS is unofficial and needs internet; Whisper struggles with heavy code-mixing; 25 MB audio limit; free-tier rate limits.

**17. How are secrets kept safe?**
Locally in `.env`, which is in `.gitignore`. On Streamlit Cloud in the Secrets manager. `get_setting()` checks environment variables, then `st.secrets`. No key is ever written in code.

**18. What would you improve next?**
Caching results per transcript hash, a second "reviewer" LLM pass for translations, letting students edit flagged cards before export, and storing history per student.

**19. Why only three LLM calls?**
Fewer calls means faster results and staying inside free-tier limits. Concepts and bilingual explanations are generated together because the explanations need the concept context anyway.

**20. Why temperature 0.2?**
Study materials should be factual and consistent, not creative. A low temperature makes the output more deterministic.
