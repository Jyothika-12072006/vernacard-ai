# Vernacard AI — 2–3 minute demo script

**[0:00–0:20] Problem** (show title screen)
"Hi, I'm ___. Many students like me studied in Telugu- or Hindi-medium schools and then joined English-medium engineering colleges. Lectures are fast and full of technical words. Vernacard AI turns a lecture into bilingual study materials — keeping the English technical terms, but explaining them in the student's own language."

**[0:20–0:50] Input** (Lecture Input tab)
"I can paste text, upload a TXT file, or upload an audio recording, which is transcribed with Whisper. I'll pick Telugu, type 'Python Programming', and load a sample lecture on lists and loops. Notice it has filler words like 'um' and an [inaudible] part." → Click **Generate**.
"The progress bar shows each step: cleaning, concept extraction, flashcards and the quiz — only three AI calls."

**[0:50–1:15] Transcript + safety** (scroll down)
"Here's the original next to the cleaned transcript. The change log shows exactly what was removed, so nothing disappears silently. There's a warning that part of the lecture was unclear — the app does not invent those words. Below, any concept the AI produced that isn't actually in the lecture is rejected and shown here."

**[1:15–1:40] Flashcards** (Flashcards tab)
"One card at a time, like real flashcards. I try to recall the answer, then press Reveal Answer — English and Telugu explanations appear. I mark it 'I Know' or 'Need Revision' and it moves to the next card; the progress bar tracks both. Cards marked 'Needs review' had low translation confidence. One click downloads an Anki-compatible CSV."

**[1:40–2:00] Revision sheet** (Revision Sheet tab → open PDF)
"The printable PDF has concepts, definitions in both languages, formulas, examples and a summary. Telugu renders correctly because I bundled Noto fonts and enabled HarfBuzz text shaping. Formulas the app couldn't confirm are marked 'verify manually'."

**[2:00–2:30] Quiz + pronunciation**
"The quiz hides the answers until I submit… score 4 out of 5, with explanations in English and Telugu. On the Pronunciation tab I can hear a term like 'iteration' and see a written guide, which still works offline."

**[2:30–2:50] Close**
"Under the hood it's a modular Python pipeline with validation at every step and 82 automated tests. The goal is simple: never give a student misleading study material. Thank you!"

> Tip: record with your real Gemini key so the output is live. If something is flagged, show it — the safety features are a strength of the demo.
