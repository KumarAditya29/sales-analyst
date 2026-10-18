"""Build deck/sales-analyst.pptx from deck/outline.md.

Slide text is written out here (trimmed from the outline); the full outline
section for each slide goes into its speaker notes. Two checks stop the build:
body words per slide <= MAX_WORDS, and every number shown appears in
outline.md, notes/*.md or evals/results.md.
"""
import re
import sys
import tempfile
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt
from lxml import etree
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "deck" / "sales-analyst.pptx"
SCREENS = ROOT / "docs" / "screens"
MAX_WORDS = 45

INK = RGBColor(0x1F, 0x29, 0x33)
MUTED = RGBColor(0x5B, 0x67, 0x74)
ACCENT = RGBColor(0x0F, 0x76, 0x6E)
TINT = RGBColor(0xE3, 0xF3, 0xF1)
RULE = RGBColor(0xD5, 0xDB, 0xE1)
HEAD = RGBColor(0xF1, 0xF4, 0xF6)
FONT = "Arial"

# Crops are made at build time into a temp dir; docs/screens is never modified.
CROPS = {
    "answered-chart-yoy.png": (222, 240, 1058, 722),       # sentence + chart with axis
    "answered-chart-levels.png": (216, 230, 1064, 1619),   # answer card only
    "answered-two-definitions.png": (216, 230, 1064, 1448),
    "denied.png": (216, 230, 1064, 472),
}
CROP_DIR = Path(tempfile.mkdtemp(prefix="deck-crops-"))

# ---------------------------------------------------------------- content
ROW_A_SHORT = (
    "Not chosen. Old bot: 44.3% of questions got no answer. Data traps: 252 duplicate rows, "
    "summed local currencies about 16x too high, Sales vs Net sales 9.3% apart. "
    "Usage peaked at 89 users a week, now 11 a month."
)
OPTIONS = [
    ("A", "CDO's full idea: open-ended chat analyst, meeting mode, voice in the field app",
     "Access to data", ROW_A_SHORT, "No"),
    ("B", "Governed analyst, chat only: metrics defined in code, access control, freshness shown, refuses when unsure",
     "Trust in every number", "CHOSEN as the base.", "Yes, the base"),
    ("C", "Sell-through early warning: scans per pack vs a control region",
     "The biggest problem directly",
     "CHOSEN, built into B as a named metric. Brazil South fell from 0.61 to 0.22 while Brazil Centre stayed at 0.56 to 0.54 (F2). Territory level only.",
     "Yes, built into B"),
    ("D", "Report achievement net of later returns, attributed to the order quarter",
     "The incentive blind spot",
     "CHOSEN, built into B as a named metric. BR-S FY25 Q4: 134% gross, 111% net of later returns (F6).",
     "Yes, built into B"),
    ("E", "One page per distributor: pending credits, amounts owed, stock in channel, with a freshness flag",
     "Late credit notes, and every visit", "CHOSEN as a second view in the same app.", "Yes, second view"),
]
EVAL_TABLE = [
    ["", "Governed analyst", "Plain text-to-SQL"],
    ["First run, 41 questions (correct / declined / wrong)", "32 / 0 / 9", "13 / 3 / 25"],
    ["Questions with a gold number (24), correct", "17 first run, 23 after fixes", "2"],
    ["After fixes, 41 questions", "40 / 0 / 1", "13 / 3 / 25"],
]

SLIDES = {
    1: dict(title="An analyst that gives one defined number, and says when it doesn't know",
            bullets=["Riklr AI FDE case study, Sales analyst. Kumar Aditya, iitg_dc_2502022"]),
    2: dict(title="Brazil South hit 134% of target. Net of later returns it was 111%.",
            bullets=["Sell-in rose 51% and 55%, Aug and Sep 2025.",
                     "Scans per pack sold in fell from 0.61 to 0.22 in Sep; Brazil Centre 0.56 to 0.54.",
                     "Returns Feb to Apr 2026: 181,626 packs, about USD 11.8M, 93% unsold or overstock."],
            image="answered-chart-yoy.png"),
    3: dict(title="Only 23.5% of credit notes were issued within the 30-day policy",
            bullets=["India's median is 77 days.",
                     "111 credit notes are pending, about USD 1.91M (India 97, Brazil 14).",
                     "12 distributors are withholding about USD 0.86M as a dispute, not a credit risk."]),
    4: dict(title="I would not roll it out the way it was proposed, and I cut what was asked first",
            bullets=["Half-territory test repeats the old bot's chart. Better: random within region, against prior year.",
                     "Voice and meeting mode cut: one trustworthy answer first.",
                     "Blamed on weather. My claim: warning signs were visible and nobody was looking, "
                     "not that the drought did not matter."]),
    5: dict(title="I compared five options and built the governed metric layer"),
    6: dict(title="The model picks the metric. Code does the rest.",
            boxes=["Question", "Mapper", "Metric layer", "Guarded SQL", "Answer"],
            bullets=["Mapper (the LLM) returns only metric, period, filters, breakdown.",
                     "Metric layer (YAML) compiles guarded SQL on DuckDB.",
                     "Answer carries definition and freshness. Role access enforced in code, not the prompt."]),
    7: dict(title="A number, its definition, and how fresh it is",
            images=[("answered-chart-levels.png", "Sell-through chart"),
                    ("answered-two-definitions.png", "Two definitions"),
                    ("denied.png", "Denied")]),
    8: dict(title="32 of 41 right on the first run, against 13",
            bullets=["Same model; hand-written key; one baseline sample.",
                     "Baseline declined five access questions without data, but returned data with no access check on two (Q19, Q41).",
                     "Fixes used the same 41 questions, so 32 against 13 is the number to trust."]),
    9: dict(title="Testing found problems in my answer key and in the analyst",
            bullets=["Key and scorer (32 to 39), both systems: Q11 unit, Q18 sentence number, "
                     "Q13/Q22/Q24 breakdowns, Q6/Q23 refusals with nothing leaked.",
                     "Analyst (39 to 40): \"in USD\" a display unit, not a filter (Q34); "
                     "access checked before \"which period?\" (Q6, Q23)."]),
    10: dict(title="What it changes, and what I left out",
             left_head="Impact",
             left=["134% → 111% net of returns; USD 11.8M returned Feb–Apr.",
                   "Sales USD 560.3M vs net 508.4M: 9.3% gap.",
                   "~USD 0.004/question."],
             right_head="Not built",
             right=["Voice, meeting mode, risk score, Marathi, Portuguese.",
                    "Limits: credit-note list (Q4), two-season distributor view (Q5), Brazil stale after 21 Sep."]),
}


# ---------------------------------------------------------------- helpers
def outline_sections():
    text = (ROOT / "deck" / "outline.md").read_text()
    parts = re.split(r"(?m)^# Slide (\d+):.*\n", text)
    return {int(parts[i]): parts[i + 1].strip() for i in range(1, len(parts), 2)}


def style(run, size, bold=False, color=INK):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color


def add_title(slide, text, size=30, top=0.45, height=1.35, width=12.2):
    t = slide.shapes.title
    t.left, t.top, t.width, t.height = Inches(0.55), Inches(top), Inches(width), Inches(height)
    tf = t.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.text = text
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.LEFT
    style(p.runs[0], size, bold=True)
    return t


def add_bullets(slide, items, left, top, width, height, size=20, bullet=True):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    indent = Emu(int(Pt(size) * 0.9))
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(12)
        r = p.add_run()
        r.text = item
        style(r, size)
        pPr = p._p.get_or_add_pPr()
        if bullet:
            pPr.set("marL", str(int(indent)))
            pPr.set("indent", str(-int(indent)))
            clr = etree.SubElement(pPr, qn("a:buClr"))
            etree.SubElement(clr, qn("a:srgbClr")).set("val", "0F766E")
            etree.SubElement(pPr, qn("a:buFont")).set("typeface", "Arial")
            etree.SubElement(pPr, qn("a:buChar")).set("char", "\u2022")
        else:
            pPr.set("marL", "0")
            pPr.set("indent", "0")
            etree.SubElement(pPr, qn("a:buNone"))
    return tb


def add_picture_fit(slide, name, left, top, max_w, max_h):
    path = SCREENS / name
    with Image.open(path) as im:
        if name in CROPS:
            im = im.crop(CROPS[name])
            path = CROP_DIR / name
            im.save(path)
        w, h = im.size
    scale = min(max_w / w, max_h / h)
    pw, ph = w * scale, h * scale
    x = left
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(top), Inches(pw), Inches(ph))
    pic.line.color.rgb = RULE
    pic.line.width = Pt(0.75)
    return pic


def set_cell(cell, text, size, bold=False, fill=None, color=INK):
    cell.text = ""
    tf = cell.text_frame
    tf.word_wrap = True
    r = tf.paragraphs[0].add_run()
    r.text = text
    style(r, size, bold=bold, color=color)
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = cell.margin_right = Inches(0.08)
    cell.margin_top = cell.margin_bottom = Inches(0.04)
    cell.fill.solid()
    cell.fill.fore_color.rgb = fill if fill is not None else RGBColor(0xFF, 0xFF, 0xFF)


def add_table(slide, rows, widths, left, top, size, chosen_rows=(), header=True):
    shape = slide.shapes.add_table(len(rows), len(widths), Inches(left), Inches(top),
                                   Inches(sum(widths)), Inches(0.4 * len(rows)))
    tbl = shape.table
    tblPr = shape._element.graphic.graphicData.tbl.tblPr
    tblPr.set("bandRow", "0")
    tblPr.set("firstRow", "0")
    for i, w in enumerate(widths):
        tbl.columns[i].width = Inches(w)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            is_head = header and r == 0
            fill = HEAD if is_head else (TINT if r in chosen_rows else None)
            set_cell(tbl.cell(r, c), text, size, bold=is_head or (c == 0 and not is_head),
                     fill=fill, color=ACCENT if (c == len(row) - 1 and r in chosen_rows) else INK)
    return tbl


def accent_rule(slide):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.55), Inches(0.3), Inches(0.9), Inches(0.07))
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()


# ---------------------------------------------------------------- build
def build():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    layout = prs.slide_layouts[5]  # Title Only
    notes = outline_sections()
    shown = {}  # slide no -> list of all text shown (for number check)
    body = {}   # slide no -> list of body strings (for word count)

    for n in range(1, 11):
        spec = SLIDES[n]
        s = prs.slides.add_slide(layout)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        shown[n] = [spec["title"]]
        body[n] = []
        if n != 1:
            accent_rule(s)

        if n == 1:
            accent_rule(s)
            add_title(s, spec["title"], size=40, top=2.2, height=2.2, width=11.5)
            add_bullets(s, spec["bullets"], 0.55, 4.7, 11.5, 1.0, size=18, bullet=False)
            body[n] += spec["bullets"]
        elif n == 2:
            add_title(s, spec["title"], size=28)
            add_bullets(s, spec["bullets"], 0.55, 2.0, 3.7, 4.8, size=16)
            add_picture_fit(s, spec["image"], 4.5, 1.9, 8.3, 5.2)
            body[n] += spec["bullets"]
        elif n in (3, 4, 9):
            add_title(s, spec["title"])
            add_bullets(s, spec["bullets"], 0.55, 2.3, 11.8, 4.5, size=22)
            body[n] += spec["bullets"]
        elif n == 5:
            add_title(s, spec["title"], height=0.9)
            rows = [["", "Option", "Fixes", "Why / why not", "Chosen"]] + [list(o) for o in OPTIONS]
            add_table(s, rows, [0.4, 2.9, 1.8, 5.5, 1.6], 0.55, 1.5, 13, chosen_rows=(2, 3, 4, 5))
            shown[n] += [c for r in rows for c in r]
        elif n == 6:
            add_title(s, spec["title"])
            bw, gap, x0, y = 2.0, 0.55, 0.55, 2.2
            for i, label in enumerate(spec["boxes"]):
                x = x0 + i * (bw + gap)
                box = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(bw), Inches(1.1))
                box.fill.solid()
                box.fill.fore_color.rgb = ACCENT if label == "Mapper" else TINT
                box.line.color.rgb = ACCENT
                box.line.width = Pt(1.25)
                tf = box.text_frame
                tf.text = label
                tf.vertical_anchor = MSO_ANCHOR.MIDDLE
                tf.paragraphs[0].alignment = PP_ALIGN.CENTER
                style(tf.paragraphs[0].runs[0], 18, bold=True,
                      color=RGBColor(0xFF, 0xFF, 0xFF) if label == "Mapper" else INK)
                if i < len(spec["boxes"]) - 1:
                    arrow = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + bw + 0.1), Inches(y + 0.4),
                                               Inches(gap - 0.2), Inches(0.3))
                    arrow.fill.solid()
                    arrow.fill.fore_color.rgb = MUTED
                    arrow.line.fill.background()
            add_bullets(s, spec["bullets"], 0.55, 4.0, 12.0, 3.0, size=20)
            body[n] += spec["boxes"] + spec["bullets"]
        elif n == 7:
            add_title(s, spec["title"], height=0.9)
            top, max_h, gap = 1.45, 5.3, 0.3
            x = 0.55
            for name, cap in spec["images"]:
                if name == "denied.png":
                    max_w = 13.333 - 0.55 - x
                    pic = add_picture_fit(s, name, x, top, max_w, max_h)
                else:
                    pic = add_picture_fit(s, name, x, top, 99, max_h)
                px, pw = Emu(pic.left).inches, Emu(pic.width).inches
                cb = s.shapes.add_textbox(Inches(px), Emu(pic.top + pic.height + Inches(0.08)),
                                          Inches(pw), Inches(0.4))
                cb.text_frame.text = cap
                cb.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
                style(cb.text_frame.paragraphs[0].runs[0], 14, color=MUTED)
                body[n].append(cap)
                x = px + pw + gap
        elif n == 8:
            add_title(s, spec["title"])
            add_table(s, EVAL_TABLE, [5.6, 3.3, 3.0], 0.55, 1.7, 15)
            shown[n] += [c for r in EVAL_TABLE for c in r]
            add_bullets(s, spec["bullets"], 0.55, 4.2, 12.0, 3.0, size=17)
            body[n] += spec["bullets"]
        elif n == 10:
            add_title(s, spec["title"])
            for x, head, items in ((0.55, spec["left_head"], spec["left"]),
                                   (6.9, spec["right_head"], spec["right"])):
                hb = s.shapes.add_textbox(Inches(x), Inches(2.1), Inches(5.9), Inches(0.5))
                hb.text_frame.text = head
                style(hb.text_frame.paragraphs[0].runs[0], 16, bold=True, color=ACCENT)
                add_bullets(s, items, x, 2.7, 5.9, 4.0, size=20)
                body[n] += items
        s.notes_slide.notes_text_frame.text = notes[n]
        shown[n] += body[n]

    return prs, shown, body


def words(text):
    return [w for w in text.split() if re.search(r"[A-Za-z0-9]", w)]


def check(shown, body):
    ok = True
    for n, items in sorted(body.items()):
        count = sum(len(words(t)) for t in items)
        flag = "" if count <= MAX_WORDS else "  <-- OVER"
        print(f"slide {n:2d}: {count:3d} body words{flag}")
        ok &= count <= MAX_WORDS
    corpus = "\n".join(
        [(ROOT / "deck" / "outline.md").read_text(), (ROOT / "evals" / "results.md").read_text()]
        + [p.read_text() for p in sorted((ROOT / "notes").glob("*.md"))]
    )
    for n, items in sorted(shown.items()):
        for t in items:
            for tok in re.findall(r"\d[\d,]*(?:\.\d+)?", t):
                if not re.search(r"(?<![\d.,])" + re.escape(tok) + r"(?![\d])", corpus):
                    print(f"slide {n}: number {tok!r} not found in outline/notes/evals  ({t[:50]!r})")
                    ok = False
    return ok


if __name__ == "__main__":
    prs, shown, body = build()
    if not check(shown, body):
        sys.exit("checks failed; deck not saved")
    prs.save(OUT)
    print("saved", OUT)
