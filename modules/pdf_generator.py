"""
Step 8b: printable bilingual revision sheet (PDF) + an HTML alternative.

Indian scripts need two things to print correctly:
  1. A font that contains the script's letters -> bundled Noto fonts in /fonts
  2. "Text shaping": joining consonants and vowel signs into the right
     combined shapes. ReportLab does this automatically when the
     `uharfbuzz` package is installed.
One paragraph often mixes English and Telugu, and no single font has both,
so `mixed_script_markup()` wraps each run of native letters in a
<font> tag that switches to the native font.

If a font or uharfbuzz is missing we raise FontSetupError instead of
producing a PDF full of empty boxes; the app then offers the HTML sheet.
"""
import html
import io
from datetime import date

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from utils.config import FONTS_DIR, LANGUAGES

LATIN, LATIN_BOLD = "VC-Latin", "VC-Latin-Bold"
BRAND = colors.HexColor("#4338CA")


class FontSetupError(Exception):
    """Fonts or shaping support needed for the selected language are missing."""


def _register(name: str, filename: str) -> None:
    if name in pdfmetrics.getRegisteredFontNames():
        return
    path = FONTS_DIR / filename
    if not path.exists():
        raise FontSetupError(
            f"Font file '{filename}' is missing from the fonts/ folder. Download it from "
            "https://fonts.google.com/noto and place it in fonts/, or use the HTML sheet instead.")
    pdfmetrics.registerFont(TTFont(name, str(path)))


def register_fonts(language: str) -> str | None:
    """Register fonts and return the native font name (None for English)."""
    _register(LATIN, "NotoSans-Regular.ttf")
    _register(LATIN_BOLD, "NotoSans-Bold.ttf")
    # Lets <b> and <i> tags inside paragraphs pick the right font file
    registerFontFamily(LATIN, normal=LATIN, bold=LATIN_BOLD, italic=LATIN, boldItalic=LATIN_BOLD)
    font_file = LANGUAGES[language]["font"]
    if font_file is None:
        return None
    try:
        import uharfbuzz  # noqa: F401  (needed by ReportLab for Indic shaping)
    except ImportError:
        raise FontSetupError("Install `uharfbuzz` (pip install uharfbuzz) so "
                             f"{language} letters join correctly in the PDF.")
    name = f"VC-{language}"
    _register(name, font_file)
    registerFontFamily(name, normal=name, bold=name, italic=name, boldItalic=name)
    return name


def mixed_script_markup(text: str, language: str, native_font: str | None) -> str:
    """Escape text and wrap native-script runs in <font name=...> tags."""
    text = str(text or "")
    block = LANGUAGES[language]["range"]
    if not native_font or block is None:
        return html.escape(text).replace("\n", "<br/>")
    low, high = block
    runs, current, current_is_native = [], "", False
    for ch in text:
        is_native = low <= ord(ch) <= high
        is_neutral = not ch.isalpha() and not is_native  # spaces, digits, punctuation
        if is_neutral or is_native == current_is_native or not current:
            if not current:
                current_is_native = is_native
            current += ch
        else:
            runs.append((current, current_is_native))
            current, current_is_native = ch, is_native
    if current:
        runs.append((current, current_is_native))
    out = []
    for run, native in runs:
        escaped = html.escape(run).replace("\n", "<br/>")
        out.append(f'<font name="{native_font}">{escaped}</font>' if native else escaped)
    return "".join(out)


def _styles():
    # shaping=1 tells ReportLab to run HarfBuzz text shaping (joins Indic letters)
    ParagraphStyle.defaults["shaping"] = 1
    base = dict(fontName=LATIN, fontSize=10, leading=15)
    return {
        "title": ParagraphStyle("t", fontName=LATIN_BOLD, fontSize=20, leading=26,
                                textColor=BRAND, alignment=TA_CENTER),
        "meta": ParagraphStyle("m", fontName=LATIN, fontSize=10, leading=14,
                               textColor=colors.grey, alignment=TA_CENTER),
        "h": ParagraphStyle("h", fontName=LATIN_BOLD, fontSize=13, leading=18,
                            textColor=BRAND, spaceBefore=12, spaceAfter=6),
        "body": ParagraphStyle("b", **base),
        "cell": ParagraphStyle("c", fontName=LATIN, fontSize=9, leading=14),
        "cellb": ParagraphStyle("cb", fontName=LATIN_BOLD, fontSize=9, leading=14),
        "warn": ParagraphStyle("w", fontName=LATIN, fontSize=9, leading=13,
                               textColor=colors.HexColor("#92400E")),
    }


def build_revision_pdf(concepts: dict, subject: str, language: str) -> bytes:
    """Create the 7-section revision sheet and return the PDF bytes."""
    native_font = register_fonts(language)
    s = _styles()
    m = lambda t: mixed_script_markup(t, language, native_font)  # noqa: E731
    native_label = language if language != "English" else "Simple explanation"

    story = [
        Paragraph(html.escape(concepts["lecture_title"]), s["title"]),
        Paragraph(f"Subject: {html.escape(subject or 'Not specified')} &nbsp;|&nbsp; "
                  f"Language: {language} &nbsp;|&nbsp; {date.today():%d %b %Y}", s["meta"]),
        Spacer(1, 8),
    ]

    flagged = [c["term"] for c in concepts["concepts"] if c.get("needs_review")]
    unclear = concepts.get("missing_or_unclear", [])
    if flagged or unclear:
        notes = []
        if flagged:
            notes.append("Check these items with your lecturer or notes: " + ", ".join(flagged))
        notes += [f"Unclear in lecture: {u}" for u in unclear]
        box = Table([[Paragraph("<br/>".join(m(n) for n in notes), s["warn"])]],
                    colWidths=[170 * mm])
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEF3C7")),
                                 ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#F59E0B")),
                                 ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                                 ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story += [box, Spacer(1, 6)]

    # 1-2. Important concepts (quick list)
    story.append(Paragraph("1. Important Concepts", s["h"]))
    story.append(Paragraph(m(" • ".join(c["term"] for c in concepts["concepts"])), s["body"]))

    # 3-4. Definitions table: term | English | native
    story.append(Paragraph(f"2. Definitions (English and {native_label})", s["h"]))
    rows = [[Paragraph("Term", s["cellb"]), Paragraph("English definition", s["cellb"]),
             Paragraph(native_label, s["cellb"])]]
    for c in concepts["concepts"]:
        term = m(c["term"]) + (" <font color='#B45309'>[REVIEW]</font>" if c.get("needs_review") else "")
        rows.append([Paragraph(term, s["cellb"]), Paragraph(m(c["english_definition"]), s["cell"]),
                     Paragraph(m(c.get("native_explanation", "")), s["cell"])])
    table = Table(rows, colWidths=[35 * mm, 67 * mm, 68 * mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E0E7FF")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C7D2FE")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
    ]))
    story.append(table)

    # 5. Formulas
    story.append(Paragraph("3. Important Formulas", s["h"]))
    if not concepts["formulas"]:
        story.append(Paragraph("No formulas were stated in this lecture.", s["body"]))
    for f in concepts["formulas"]:
        flag = " <font color='#B45309'>[VERIFY MANUALLY]</font>" if f.get("needs_verification") else ""
        variables = "; ".join(f"{v.get('symbol', '')} = {v.get('meaning', '')}"
                              for v in f.get("variables", []) if isinstance(v, dict))
        text = f"<b>{m(f['expression'])}</b>{flag}<br/>{m(f.get('explanation_en', ''))}"
        if variables:
            text += f"<br/><i>Variables:</i> {m(variables)}"
        if f.get("explanation_native") and language != "English":
            text += f"<br/>{m(f['explanation_native'])}"
        story += [Paragraph(text, s["body"]), Spacer(1, 6)]

    # 6. Examples
    story.append(Paragraph("4. Examples", s["h"]))
    examples = [c for c in concepts["concepts"] if c.get("example")]
    for c in examples:
        story.append(Paragraph(f"<b>{m(c['term'])}:</b> {m(c['example'])}", s["body"]))
    if not examples:
        story.append(Paragraph("No examples were given in this lecture.", s["body"]))

    # 7. Summary
    story.append(Paragraph("5. Quick Revision Summary", s["h"]))
    story.append(Paragraph(m(concepts.get("summary_en", "")), s["body"]))
    if concepts.get("summary_native") and language != "English":
        story += [Spacer(1, 6), Paragraph(m(concepts["summary_native"]), s["body"])]

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm,
                            topMargin=18 * mm, bottomMargin=18 * mm,
                            title=concepts["lecture_title"], author="Vernacard AI")
    doc.build(story)
    return buffer.getvalue()


def build_revision_html(concepts: dict, subject: str, language: str) -> str:
    """Browser-rendered alternative: always shapes Indian scripts correctly.
    Students can open it and use the browser's Print -> Save as PDF."""
    e = html.escape
    rows = "".join(
        f"<tr><td><b>{e(c['term'])}</b>{' ⚠️' if c.get('needs_review') else ''}</td>"
        f"<td>{e(c['english_definition'])}</td><td>{e(c.get('native_explanation', ''))}</td></tr>"
        for c in concepts["concepts"])
    formulas = "".join(
        f"<li><code>{e(f['expression'])}</code>{' ⚠️ verify' if f.get('needs_verification') else ''}"
        f" — {e(f.get('explanation_en', ''))}<br>{e(f.get('explanation_native', ''))}</li>"
        for f in concepts["formulas"]) or "<li>No formulas in this lecture.</li>"
    examples = "".join(f"<li><b>{e(c['term'])}:</b> {e(c['example'])}</li>"
                       for c in concepts["concepts"] if c.get("example")) or "<li>None given.</li>"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{e(concepts['lecture_title'])}</title>
<link href="https://fonts.googleapis.com/css2?family=Noto+Sans:wght@400;700&family=Noto+Sans+Telugu&family=Noto+Sans+Devanagari&family=Noto+Sans+Tamil&family=Noto+Sans+Kannada&family=Noto+Sans+Malayalam&display=swap" rel="stylesheet">
<style>body{{font-family:'Noto Sans','Noto Sans Telugu','Noto Sans Devanagari','Noto Sans Tamil','Noto Sans Kannada','Noto Sans Malayalam',sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#1e293b;line-height:1.6}}
h1{{color:#4338ca;text-align:center}}h2{{color:#4338ca;border-bottom:2px solid #e0e7ff}}table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #c7d2fe;padding:6px;vertical-align:top}}th{{background:#e0e7ff}}</style></head><body>
<h1>{e(concepts['lecture_title'])}</h1><p style="text-align:center">Subject: {e(subject)} | Language: {e(language)}</p>
<h2>Concepts and definitions</h2><table><tr><th>Term</th><th>English</th><th>{e(language)}</th></tr>{rows}</table>
<h2>Formulas</h2><ul>{formulas}</ul><h2>Examples</h2><ul>{examples}</ul>
<h2>Quick revision summary</h2><p>{e(concepts.get('summary_en', ''))}</p><p>{e(concepts.get('summary_native', ''))}</p>
</body></html>"""
