#!/usr/bin/env python3
"""Build the VeriForge Innodata AI Hackathon 2026 submission deck.

Input : presentation_src/template_with_slots.pptx -- the official template
        ("Innodata | IDEA SUBMISSION.pptx") with six extra copies of its own content
        slide inserted (see build.sh). Master, theme, backgrounds, logos and embedded
        fonts are the template's own.
Output: submission/VeriForge_Innodata_2026_Submission.pptx

Every figure on the slides comes from runs/harbor/harbor_20261206T154213Z_57d9ac6c/
or from `make test`; see submission/PRESENTATION_CONTENT.md for the source of each.
"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

HERE = Path(__file__).resolve().parent
SRC = HERE / "template_with_slots.pptx"
OUT = HERE.parent / "VeriForge_Innodata_2026_Submission.pptx"
ASSETS = HERE / "assets"

# Template palette (sampled from the official template) and supporting tones.
INK = RGBColor(0x0F, 0x10, 0x16)
BLUE = RGBColor(0x17, 0x6E, 0xB8)
ORANGE = RGBColor(0xDC, 0x83, 0x35)
GREY = RGBColor(0x4A, 0x51, 0x60)
MUTED = RGBColor(0x6B, 0x72, 0x80)
CARD = RGBColor(0xF2, 0xF5, 0xF9)
LINE = RGBColor(0xD8, 0xDF, 0xE8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN = RGBColor(0x1E, 0x8A, 0x4C)
RED = RGBColor(0xC2, 0x41, 0x2D)
BLUE_TINT = RGBColor(0xE4, 0xEF, 0xF9)
ORANGE_TINT = RGBColor(0xFB, 0xEE, 0xE2)
DARK2 = RGBColor(0x1E, 0x22, 0x2C)

HEAD = "League Spartan"   # embedded in the template
BODY = "Roboto"           # embedded in the template
MONO = "Courier New"

SHA = "57d9ac6c2cf793217c7d7b5386281539f17d701c"


# ----------------------------------------------------------------------------- helpers
def _font(run, size, color, bold=False, face=BODY, italic=False):
    f = run.font
    f.size = Pt(size)
    f.bold = bold
    f.italic = italic
    f.name = face
    f.color.rgb = color


def text(slide, x, y, w, h, paras, size=12, color=INK, bold=False, face=BODY,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space_after=0, name=None,
         line_spacing=None):
    """paras: str | list of paragraphs; a paragraph is str or list of (text, opts) runs."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    tf.vertical_anchor = anchor
    if isinstance(paras, str):
        paras = [paras]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if space_after:
            p.space_after = Pt(space_after)
        if line_spacing:
            p.line_spacing = line_spacing
        runs = [(para, {})] if isinstance(para, str) else para
        for t, o in runs:
            r = p.add_run()
            r.text = t
            _font(r, o.get("size", size), o.get("color", color), o.get("bold", bold),
                  o.get("face", face), o.get("italic", False))
    return tb


def box(slide, x, y, w, h, fill=CARD, line=None, radius=0.08, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
        name=None, line_w=0.75):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        s.name = name
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(line_w)
    s.shadow.inherit = False
    s.text_frame.text = ""
    return s


def badge(slide, x, y, d, label, fill=BLUE, color=WHITE, size=11):
    c = box(slide, x, y, d, d, fill=fill, shape=MSO_SHAPE.OVAL)
    tf = c.text_frame
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(tf, side, 0)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    _font(r, size, color, True, HEAD)
    return c


def arrow(slide, x1, y1, x2, y2, color=MUTED, width=1.5, head=True):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1),
                                   Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    if head:
        ln = c.line._get_or_add_ln()
        tail = ln.makeelement(qn("a:tailEnd"), {"type": "triangle", "w": "med", "len": "med"})
        ln.append(tail)
    return c


def clear_template_text(slide, keep_names=()):
    """Remove the template's instruction text boxes (keeps background picture + stripe)."""
    for sh in list(slide.shapes):
        if sh.shape_type == 17 and sh.name not in keep_names:  # TEXT_BOX
            sh._element.getparent().remove(sh._element)


def header(slide, label, title):
    """Template-question label (keeps the template's prompt) + one-line message title."""
    text(slide, 0.45, 0.70, 9.1, 0.25, label.upper(), size=10, color=BLUE, bold=True,
         face=HEAD, name="Section label")
    text(slide, 0.45, 0.93, 9.1, 0.5, title, size=21, color=INK, bold=True, face=HEAD,
         name="Title")


def notes(slide, body):
    slide.notes_slide.notes_text_frame.text = body


# ----------------------------------------------------------------------------- slides
def s01_title(s):
    # Keep the template's three label boxes; fill them in place.
    for sh in s.shapes:
        if not sh.has_text_frame:
            continue
        t = sh.text_frame.text.strip()
        value = {"Team Name :": "VeriForge",
                 "Team Leader Name :": "Shivangi Singh",
                 "Problem Statement :": "Track 1 — Coding Task Factory"}.get(t)
        if value:
            p = sh.text_frame.paragraphs[0]
            base = p.runs[0]
            r = p.add_run()
            r.text = "  " + value
            _font(r, 18, BLUE, True, "League Spartan Medium")
            sh.width = Inches(6.2)
    text(s, 0.42, 3.03, 9.2, 0.35,
         [[("VeriForge  ", {"bold": True, "color": INK, "face": HEAD, "size": 15}),
           ("From existing codebases to execution-verified coding challenges",
            {"color": GREY, "size": 13})]], name="Tagline")
    # Target card on the right
    box(s, 6.75, 3.5, 2.8, 1.6, fill=CARD, line=LINE, name="Target card")
    rows = [("Target", "pallets/click 8.5.1"), ("Baseline", "57d9ac6c"),
            ("Harbor", "0.25.0"), ("Result", "5 tasks · 10/10 runs")]
    for i, (k, v) in enumerate(rows):
        y = 3.65 + i * 0.34
        text(s, 6.95, y, 0.85, 0.3, k, size=11, color=MUTED)
        text(s, 7.8, y, 1.7, 0.3, v, size=11, color=INK, bold=True,
             face=MONO if k == "Baseline" else BODY)
    notes(s, "VeriForge, our Track 1 Coding Task Factory submission. In one line: from one "
             "verified commit of pallets/click, VeriForge produces five feature-development "
             "tasks in Harbor format and proves each one by running it.")


def s02_brief(s):
    clear_template_text(s)
    header(s, "Brief about the idea",
           "Generating a coding task is easy. Proving it is valid is the hard part")
    text(s, 0.45, 1.6, 4.3, 0.3, "Where naive task generators fail", size=13, bold=True,
         face=HEAD, color=INK)
    fails = [("The “new” feature already exists", "in the codebase or upstream"),
             ("The reference solution never ran", "so nobody knows the task is solvable"),
             ("Tests don’t discriminate", "a wrong implementation passes too"),
             ("Bug fixes and near-duplicates", "pass for five “different” features")]
    for i, (a, b) in enumerate(fails):
        y = 2.02 + i * 0.78
        badge(s, 0.45, y + 0.04, 0.36, "×", fill=RED, size=14)
        text(s, 0.98, y, 3.8, 0.3, a, size=13, bold=True, color=INK)
        text(s, 0.98, y + 0.3, 3.8, 0.3, b, size=11.5, color=GREY)
    box(s, 5.05, 1.6, 4.5, 3.7, fill=INK, radius=0.05, name="Solution card")
    text(s, 5.35, 1.82, 3.9, 0.3, "OUR SOLUTION", size=10, bold=True, color=ORANGE, face=HEAD)
    text(s, 5.35, 2.1, 3.9, 0.4, "VeriForge", size=22, bold=True, color=WHITE, face=HEAD)
    text(s, 5.35, 2.6, 3.95, 1.3,
         "An automated factory that reads a real repository at a pinned commit, discovers "
         "missing features, packages them as Harbor tasks, and accepts a task only when "
         "execution proves it.", size=12.5, color=WHITE)
    text(s, 5.35, 3.98, 3.95, 1.15,
         [[("“We don’t just generate coding challenges. We prove that they are "
            "solvable, testable, distinct and reproducibly valid.”",
            {"italic": True})]], size=13, color=ORANGE, bold=True)
    notes(s, "Anyone can prompt a model for a coding task. The hard part is knowing that the "
             "feature is really missing, that a solution exists and passes, that the tests "
             "reject wrong code, and that five tasks are really different. VeriForge treats "
             "every task as a claim that must be proven by execution before it is accepted.")


def s03_opportunity(s):
    clear_template_text(s)
    header(s, "Opportunity", "Every task ships with its own execution proof")
    cols = [("How is it different?",
             "Manual benchmarks don’t scale, and generate-only tools never run their "
             "output. VeriForge accepts a task only on execution evidence."),
            ("How does it solve the problem?",
             "The baseline must fail, the reference must pass, nothing may regress, mutants "
             "must be caught, and Harbor itself must agree."),
            ("Unique selling point",
             "A proof bundle per task: Harbor NOP/ORACLE runs, mutation results, an isolation "
             "probe and byte-identical replay.")]
    for i, (h, b) in enumerate(cols):
        x = 0.45 + i * 3.08
        box(s, x, 1.6, 2.9, 2.2, fill=CARD, line=LINE)
        badge(s, x + 0.22, 1.8, 0.42, str(i + 1), fill=BLUE if i < 2 else ORANGE, size=13)
        text(s, x + 0.22, 2.35, 2.5, 0.3, h, size=13, bold=True, face=HEAD)
        text(s, x + 0.22, 2.72, 2.5, 1.0, b, size=11.5, color=GREY)
    stats = [("5/5", "NOP runs = 0.0"), ("5/5", "ORACLE runs = 1.0"),
             ("43/43", "broken implementations caught"), ("5/5", "packages replayed byte-identical")]
    for i, (n, l) in enumerate(stats):
        x = 0.45 + i * 2.3
        text(s, x, 4.05, 2.2, 0.55, n, size=28, bold=True, color=BLUE, face=HEAD)
        text(s, x, 4.6, 2.15, 0.5, l, size=11, color=GREY)
    notes(s, "Three questions from the template. What is different: acceptance is decided by "
             "execution, not by how plausible the text looks. How it solves the problem: five "
             "gates per task. The USP is that every task carries its own evidence. The numbers "
             "along the bottom are measured, and we come back to each one.")


def s04_capabilities(s):
    clear_template_text(s)
    header(s, "List of features offered by the solution",
           "Six capabilities behind one accept-or-reject pipeline")
    tiles = [("Pinned-baseline ingestion",
              "Fetches the exact SHA; verifies HEAD, tree, version and licence; upstream "
              "suite green (2,434 passed)"),
             ("Static repository intelligence",
              "AST-only map of the codebase: 81 classes, 64 public exports. Click is never "
              "imported"),
             ("Novelty and scope screening",
              "Rejects features that already exist (baseline and upstream), bug fixes and "
              "near-duplicates"),
             ("Harbor-native packaging",
              "Every package scaffolded by harbor task init; harbor lint 0 findings; loader 5/5"),
             ("Execution-based verification",
              "Local container proof, then Harbor NOP, ORACLE and an isolation probe per task"),
             ("Mutation testing and replay",
              "Broken references must be caught; packages must regenerate byte-identically")]
    for i, (h, b) in enumerate(tiles):
        col, row = i % 3, i // 3
        x, y = 0.45 + col * 3.08, 1.6 + row * 1.9
        box(s, x, y, 2.9, 1.72, fill=CARD, line=LINE)
        badge(s, x + 0.2, y + 0.2, 0.4, f"{i + 1:02d}", fill=BLUE if i < 3 else ORANGE, size=11)
        text(s, x + 0.75, y + 0.22, 2.05, 0.4, h, size=12.5, bold=True, face=HEAD,
             anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.2, y + 0.75, 2.55, 0.9, b, size=11, color=GREY)
    notes(s, "These are the capabilities of VeriForge itself. The top row is analysis: pin the "
             "baseline, map the code, screen proposals. The bottom row is proof: Harbor-native "
             "packages, execution, mutation testing and replay.")


def s05_five_tasks(s):
    clear_template_text(s)
    header(s, "The five generated features", "Five genuinely different features, not bug fixes")
    cards = [("01", "Command aliases", "hard", "aliases=[\"ls\"]",
              "Groups resolve alternative names; help shows list (ls, l)",
              "Command resolution", "20"),
             ("02", "click.Duration type", "medium", "click.Duration()",
              "Parses 1h30m or 1.5d into a bounded timedelta",
              "Type conversion", "38"),
             ("03", "@file response files", "hard", "response_file_prefix",
              "Expands @args.txt recursively and detects cycles",
              "Argument parsing", "16"),
             ("04", "Examples in --help", "easy", "examples=[...]",
              "Unwrapped $ tool deploy ... lines in an Examples: section",
              "Help formatting", "11"),
             ("05", "Mutually exclusive options", "medium", "mutually_exclusive",
              [("--json", {"face": MONO, "bold": True}), (" with ", {}), ("--yaml", {"face": MONO, "bold": True}), (" raises UsageError (exit 2)", {})],
              "Parse-time validation", "17")]
    w, gap = 1.74, 0.105
    for i, (n, name, diff, api, cap, distinct, f2p) in enumerate(cards):
        x = 0.45 + i * (w + gap)
        box(s, x, 1.58, w, 3.38, fill=CARD, line=LINE)
        text(s, x + 0.15, 1.72, 0.6, 0.35, n, size=18, bold=True, color=BLUE, face=HEAD)
        chip_fill = {"hard": ORANGE, "medium": BLUE, "easy": GREEN}[diff]
        chip = box(s, x + w - 0.8, 1.76, 0.66, 0.24, fill=chip_fill, radius=0.5)
        text(s, x + w - 0.8, 1.76, 0.66, 0.24, diff, size=9.5, bold=True, color=WHITE,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.15, 2.12, w - 0.3, 0.5, name, size=12.5, bold=True, face=HEAD,
             anchor=MSO_ANCHOR.TOP)
        text(s, x + 0.12, 2.66, w - 0.2, 0.22, api, size=8.5, color=BLUE, face=MONO, bold=True)
        text(s, x + 0.15, 2.95, w - 0.3, 0.9, [cap] if isinstance(cap, list) else cap, size=10.5, color=GREY)
        text(s, x + 0.15, 3.88, w - 0.3, 0.2, "DISTINCT BEHAVIOUR", size=8.5, color=MUTED,
             bold=True)
        text(s, x + 0.15, 4.07, w - 0.3, 0.25, distinct, size=10.5, bold=True, color=INK)
        text(s, x + 0.15, 4.4, w - 0.3, 0.45,
             [[(f2p, {"size": 16, "bold": True, "color": ORANGE, "face": HEAD}),
               ("  feature tests", {"size": 10, "color": GREY})]])
    text(s, 0.45, 5.05, 9.1, 0.3,
         "5 categories · 2 hard, 2 medium, 1 easy · each adds a new public "
         "capability to Click; no task is a bug fix", size=11, color=GREY)
    notes(s, "The five tasks. Aliases change command resolution; Duration is a new parameter "
             "type; response files change how arguments are sourced; examples change help "
             "rendering; mutually exclusive options add parse-time validation. Each one was "
             "checked to be absent at the baseline and on upstream main. Why they are useful: "
             "git/kubectl-style short commands, human-friendly timeouts, long CI invocations, "
             "discoverable usage docs, and replacing ad-hoc conflict callbacks.")


def s06_pipeline(s):
    clear_template_text(s)
    header(s, "Process flow diagram", "From one pinned commit to proven Harbor tasks")
    steps = [("Repository ingestion", "SHA 57d9ac6c verified"),
             ("Static repository intelligence", "AST map, 81 classes"),
             ("Feature proposal generation", "19 grounded proposals"),
             ("Novelty and feasibility screening", "14 rejected with evidence"),
             ("Five-feature selection", "diversity-aware ranking"),
             ("Reference implementation", "git diff, re-applied and checked"),
             ("Independent test generation", "feature + regression manifests"),
             ("Harbor package export", "task init · lint clean"),
             ("NOP / ORACLE verification", "10 Harbor runs"),
             ("Mutation testing and evidence", "43/43 caught · replay")]
    w, h, gap = 1.62, 1.32, 0.25
    for i, (a, b) in enumerate(steps):
        row, col = i // 5, i % 5
        x, y = 0.45 + col * (w + gap), 1.6 + row * 1.75
        dark = row == 1
        box(s, x, y, w, h, fill=INK if dark else CARD, line=None if dark else LINE)
        badge(s, x + 0.12, y + 0.12, 0.32, str(i + 1), fill=ORANGE if dark else BLUE, size=10)
        text(s, x + 0.12, y + 0.5, w - 0.22, 0.42, a, size=11, bold=True, face=HEAD,
             color=WHITE if dark else INK)
        text(s, x + 0.12, y + 0.88, w - 0.2, 0.26, b, size=9.5,
             color=RGBColor(0xC9, 0xCF, 0xD9) if dark else GREY)
        if col < 4:
            arrow(s, x + w + 0.03, y + h / 2, x + w + gap - 0.03, y + h / 2)
    # row 1 -> row 2 connector: down from step 5, left to step 6
    x5 = 0.45 + 4 * (w + gap) + w / 2
    x6 = 0.45 + w / 2
    y_mid = 1.6 + h + 0.22
    arrow(s, x5, 1.6 + h + 0.02, x5, y_mid, head=False)
    arrow(s, x5, y_mid, x6, y_mid, head=False)
    arrow(s, x6, y_mid, x6, 1.6 + 1.75 - 0.03)
    text(s, 3.2, 1.6 + h + 0.0, 3.6, 0.2, "only accepted proposals continue", size=9,
         color=MUTED, align=PP_ALIGN.CENTER)
    text(s, 0.45, 5.02, 9.1, 0.3,
         "A gate at every step: a task that fails any check is rejected, never patched by hand.",
         size=11, color=GREY)
    notes(s, "The ten stages. Analysis on the top row, proof on the bottom row. Harbor runs in "
             "its own Python 3.12 virtualenv and is driven only through its CLI. Nothing a "
             "stage produces is trusted until a later stage has executed it.")


def s07_repo_and_funnel(s):
    clear_template_text(s)
    header(s, "Repository intelligence and task selection",
           "19 candidates screened, 5 selected, every rejection evidenced")
    # Baseline card
    box(s, 0.45, 1.58, 3.55, 3.72, fill=INK, radius=0.04)
    text(s, 0.68, 1.74, 3.1, 0.25, "VERIFIED BASELINE", size=10, bold=True, color=ORANGE,
         face=HEAD)
    kv = [("Repository", "pallets/click"), ("Version", "8.5.1"), ("License", "BSD-3-Clause"),
          ("Harbor", "0.25.0")]
    for i, (k, v) in enumerate(kv):
        y = 2.05 + i * 0.32
        text(s, 0.68, y, 1.1, 0.28, k, size=11, color=RGBColor(0xAE, 0xB6, 0xC2))
        text(s, 1.8, y, 2.0, 0.28, v, size=11.5, bold=True, color=WHITE)
    text(s, 0.68, 3.38, 3.1, 0.22, "Baseline commit", size=11, color=RGBColor(0xAE, 0xB6, 0xC2))
    text(s, 0.68, 3.62, 3.2, 0.42, [SHA[:20], SHA[20:]], size=10.5, color=WHITE, face=MONO,
         bold=True)
    text(s, 0.68, 4.15, 3.15, 1.1,
         "5/5 verification checks. Upstream suite: 2,434 passed, 0 failed. Each task is "
         "built from a fresh export of this one unchanged commit.", size=10.5,
         color=RGBColor(0xDD, 0xE2, 0xEA))
    # Segmented bar of 19
    x0, y0, W = 4.3, 1.75, 5.25
    text(s, x0, 1.55, W, 0.22, "19 grounded proposals", size=11, bold=True, color=INK)
    segs = [(5, BLUE, "5"), (9, RGBColor(0x9A, 0xA3, 0xB0), "9"), (3, ORANGE, "3"),
            (1, RGBColor(0xE9, 0xB0, 0x7E), "1"), (1, DARK2, "1")]
    unit = W / 19
    x = x0
    for n, c, lab in segs:
        box(s, x, y0 + 0.08, n * unit - 0.03, 0.42, fill=c, shape=MSO_SHAPE.RECTANGLE)
        text(s, x, y0 + 0.08, n * unit - 0.03, 0.42, lab, size=12, bold=True, color=WHITE,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, face=HEAD)
        x += n * unit
    rows = [(BLUE, "5 selected", "passed every gate; scores 0.93–1.00"),
            (RGBColor(0x9A, 0xA3, 0xB0), "9 already exist",
             "e.g. hidden commands, envvar defaults, chaining; checked at baseline and upstream main"),
            (ORANGE, "3 too similar",
             "e.g. dependent options vs mutually exclusive (similarity 0.733)"),
            (RGBColor(0xE9, 0xB0, 0x7E), "1 maintenance note",
             "an XXX note in core.py: maintenance, not a feature"),
            (DARK2, "1 not verifiable offline",
             "path suffix filter: no verified implementation strategy")]
    for i, (c, a, b) in enumerate(rows):
        y = 2.42 + i * 0.52
        box(s, x0, y + 0.05, 0.2, 0.2, fill=c, shape=MSO_SHAPE.RECTANGLE)
        text(s, x0 + 0.33, y, 1.75, 0.3, a, size=11.5, bold=True, color=INK)
        text(s, x0 + 2.05, y + 0.01, 3.2, 0.5, b, size=10, color=GREY)
    text(s, x0, 5.1, W, 0.22, "Reasons and scores for all 19: screening.json", size=10,
         color=MUTED)
    notes(s, "One pinned baseline: pallets/click 8.5.1 at commit 57d9ac6c, BSD-3-Clause, "
             "verified on five checks, with the upstream suite green inside the task image. "
             "The factory produced 19 grounded proposals. Nine were rejected because Click "
             "already has the feature, three because a stronger similar proposal was chosen, "
             "one because it was a maintenance note rather than a feature, and one because no "
             "implementation could be verified offline. Five survive.")


def s08_dashboard(s):
    clear_template_text(s)
    header(s, "Wireframes: the real product",
           "The evidence is browsable in the VeriForge dashboard")
    for img, y, h in (("dash_evidence.png", 1.55, 2.2), ("dash_tasks.png", 3.85, 1.63)):
        pic = s.shapes.add_picture(str(ASSETS / img), Inches(0.45), Inches(y),
                                   width=Inches(4.4 if img == "dash_evidence.png" else 4.4))
        pic.line.color.rgb = LINE
        pic.line.width = Pt(0.75)
    pts = [("Approved baseline", "SHA, tree, five verification checks and the upstream suite "
                                 "result, shown before any task"),
           ("Run evidence tiles", "proposals, tasks, feature and regression test counts, "
                                  "Harbor NOP and ORACLE results"),
           ("Local vs Harbor, never mixed", "VeriForge’s own container proof and "
                                            "Harbor’s recorded rewards in separate columns"),
           ("Screening and isolation", "every proposal decision, and what the probe saw inside "
                                       "Harbor’s agent container")]
    for i, (a, b) in enumerate(pts):
        y = 1.6 + i * 0.86
        badge(s, 5.15, y + 0.02, 0.32, str(i + 1), fill=BLUE, size=10)
        text(s, 5.6, y, 3.95, 0.28, a, size=12.5, bold=True, face=HEAD)
        text(s, 5.6, y + 0.3, 3.95, 0.5, b, size=10.5, color=GREY)
    text(s, 5.15, 5.05, 4.4, 0.25, "Screenshots of /harbor, captured from the running app",
         size=10, color=MUTED)
    notes(s, "These are screenshots of the running dashboard at /harbor for the submitted run, "
             "not mock-ups. Top: the approved baseline and the run evidence. Bottom: the five "
             "tasks with local and Harbor results in separate columns.")


def s09_harbor_arch(s):
    clear_template_text(s)
    header(s, "Architecture diagram",
           "Harbor task package: the agent sees the task, never the answer")
    box(s, 0.45, 1.58, 3.65, 3.72, fill=INK, radius=0.04)
    tree = [("click-feature-00N-<name>/", WHITE),
            ("├ task.toml", WHITE),
            ("├ instruction.md", RGBColor(0x7F, 0xB8, 0xEA)),
            ("├ environment/Dockerfile", RGBColor(0x7F, 0xB8, 0xEA)),
            ("├ solution/", ORANGE),
            ("│  ├ solve.sh", ORANGE),
            ("│  └ reference.patch", ORANGE),
            ("└ tests/", ORANGE),
            ("   ├ test.sh  → grade.py", ORANGE),
            ("   ├ fail_to_pass.json", ORANGE),
            ("   ├ pass_to_pass.json", ORANGE),
            ("   └ test_<feature>.py", ORANGE)]
    text(s, 0.65, 1.78, 3.4, 3.0, [[(t, {"color": c})] for t, c in tree], size=11.5,
         face=MONO, bold=True, line_spacing=1.0)
    text(s, 0.65, 4.82, 3.4, 0.4,
         [[("■ ", {"color": RGBColor(0x7F, 0xB8, 0xEA)}), ("agent-facing   ", {}),
           ("■ ", {"color": ORANGE}), ("hidden from the agent", {})]],
         size=10, color=WHITE)
    # Flow diagram on the right
    def node(x, y, w, h, title, sub, fill=CARD, tc=INK, sc=GREY, line=LINE):
        box(s, x, y, w, h, fill=fill, line=line)
        text(s, x + 0.14, y + 0.1, w - 0.28, 0.25, title, size=11.5, bold=True, face=HEAD,
             color=tc)
        text(s, x + 0.14, y + 0.38, w - 0.28, h - 0.45, sub, size=10, color=sc)
    node(4.35, 1.58, 2.45, 1.12, "Environment image",
         "python:3.12-slim (digest-pinned); Click at 57d9ac6c, SHA asserted; pytest",
         fill=BLUE_TINT, line=None)
    node(7.1, 1.58, 2.45, 1.12, "Agent container",
         "reads instruction.md; non-root agent; no network; ORACLE runs solve.sh here",
         fill=BLUE_TINT, line=None)
    arrow(s, 6.82, 2.14, 7.08, 2.14)
    node(4.35, 3.05, 5.2, 1.1, "Separate verifier container  ·  tests/test.sh → grade.py",
         "Harbor copies the agent’s /app/src in, then uploads tests/. Runs feature tests "
         "(fail_to_pass.json) and regression tests (pass_to_pass.json) independently.",
         fill=ORANGE_TINT, line=None)
    arrow(s, 8.32, 2.72, 8.32, 3.03)
    text(s, 8.42, 2.76, 1.2, 0.25, "/app/src", size=9.5, color=MUTED, face=MONO)
    node(4.35, 4.38, 5.2, 0.92, "Reward  →  /logs/verifier/reward.txt",
         "any regression → 0.0 · all pass → 1.0 · k of n feature tests "
         "→ k/n · environment failure → no reward",
         fill=INK, tc=WHITE, sc=RGBColor(0xDD, 0xE2, 0xEA), line=None)
    arrow(s, 6.95, 4.17, 6.95, 4.36)
    notes(s, "Each task is a standard Harbor 0.25 package created with harbor task init. "
             "task.toml carries the baseline SHA, tree and licence in its metadata; network is "
             "off for both agent and verifier. The agent sees only instruction.md and the "
             "environment. Tests and the reference solution stay hidden: we measured that "
             "from inside Harbor's agent container with a probe agent. The verifier runs "
             "feature tests and regression tests separately and writes the reward. harbor "
             "lint, default and --select ALL, reports zero findings.")


def s10_validation(s):
    clear_template_text(s)
    header(s, "Validation: our main differentiator",
           "10 of 10 Harbor runs returned exactly the expected reward")
    # Matrix
    cols_x = [0.45, 2.05, 3.55]
    colw = [1.55, 1.45, 1.45]
    box(s, 2.05, 1.55, 1.42, 0.42, fill=DARK2, radius=0.15)
    box(s, 3.55, 1.55, 1.42, 0.42, fill=BLUE, radius=0.15)
    text(s, 2.05, 1.55, 1.42, 0.42, "NOP", size=13, bold=True, color=WHITE, face=HEAD,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 3.55, 1.55, 1.42, 0.42, "ORACLE", size=13, bold=True, color=WHITE, face=HEAD,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    rows = [("Code under test", ("Untouched baseline", INK), ("Reference applied", INK)),
            ("Feature tests", ("fail", RED), ("pass", GREEN)),
            ("Regression tests", ("pass", GREEN), ("pass", GREEN)),
            ("Expected reward", ("0.0", INK), ("1.0", INK))]
    for i, (lab, a, b) in enumerate(rows):
        y = 2.08 + i * 0.46
        box(s, 0.45, y, 4.52, 0.4, fill=CARD if i % 2 == 0 else WHITE)
        text(s, 0.58, y, 1.45, 0.4, lab, size=11, color=GREY, anchor=MSO_ANCHOR.MIDDLE)
        for (t, c), x in ((a, 2.05), (b, 3.55)):
            text(s, x, y, 1.42, 0.4, t, size=11.5, bold=True, color=c, align=PP_ALIGN.CENTER,
                 anchor=MSO_ANCHOR.MIDDLE)
    # Observed
    y = 3.98
    text(s, 0.58, y + 0.15, 1.45, 0.6, "Observed in Harbor", size=11, bold=True, color=INK)
    text(s, 2.05, y, 1.42, 0.62, "0.0 × 5", size=24, bold=True, color=DARK2, face=HEAD,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 3.55, y, 1.42, 0.62, "1.0 × 5", size=24, bold=True, color=BLUE, face=HEAD,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 0.45, 4.72, 4.55, 0.6,
         "Observed = rewards Harbor recorded in harbor-jobs/*/verifier/reward.txt. "
         "0 exceptions.", size=10, color=MUTED)
    # Per-task table
    x0 = 5.3
    text(s, x0, 1.55, 4.25, 0.3, "Per task: feature tests passed (NOP → ORACLE)",
         size=11.5, bold=True, color=INK)
    data = [("Command aliases", "0/20", "20/20", "1,655"),
            ("click.Duration", "0/38", "38/38", "868"),
            ("@file response files", "0/16", "16/16", "1,655"),
            ("Help examples", "0/11", "11/11", "1,655"),
            ("Mutually exclusive", "0/17", "17/17", "1,655")]
    hdr = ("Task", "NOP", "ORACLE", "Regression")
    xs, ws = [x0, x0 + 1.75, x0 + 2.45, x0 + 3.2], [1.75, 0.7, 0.75, 1.05]
    for j, h in enumerate(hdr):
        text(s, xs[j], 1.92, ws[j], 0.25, h, size=9.5, bold=True, color=MUTED,
             align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER)
    for i, row in enumerate(data):
        y = 2.2 + i * 0.42
        box(s, x0, y, 4.25, 0.38, fill=CARD if i % 2 == 0 else WHITE)
        for j, v in enumerate(row):
            c = [INK, DARK2, BLUE, GREEN][j]
            text(s, xs[j] + (0.1 if j == 0 else 0), y, ws[j], 0.38, v, size=10.5,
                 bold=j > 0, color=c, anchor=MSO_ANCHOR.MIDDLE,
                 align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER)
    text(s, x0, 4.35, 4.25, 0.95,
         "Regression tests passed in both NOP and ORACLE for every task. Five more Harbor "
         "runs with an isolation probe: no /tests, no /solution and HTTP(S) egress blocked, "
         "5/5.", size=10.5, color=GREY)
    notes(s, "This is the core claim. NOP leaves the repository untouched: feature tests must "
             "fail, regression tests must pass, reward 0. ORACLE applies the reference: "
             "everything passes, reward 1. These are observed rewards that Harbor itself "
             "recorded, 0.0 five times and 1.0 five times, not expected values. Regression "
             "tests stay green in both, so the feature tests are the only thing that moves the "
             "reward.")


def s11_reliability(s):
    clear_template_text(s)
    header(s, "Reliability: mutation testing and reproducibility",
           "The tests reject wrong code, and the factory reproduces itself")
    box(s, 0.45, 1.58, 3.7, 3.72, fill=INK, radius=0.04)
    text(s, 0.7, 1.72, 3.2, 0.25, "MUTATION TESTING", size=10, bold=True, color=ORANGE,
         face=HEAD)
    text(s, 0.7, 1.98, 3.2, 0.85, "43/43", size=46, bold=True, color=WHITE, face=HEAD)
    text(s, 0.7, 2.85, 3.25, 0.5, "deliberately broken reference implementations caught",
         size=12, color=WHITE, bold=True)
    text(s, 0.7, 3.4, 3.25, 0.5,
         "20 semantic mutants (4 per task) + 23 single-edit ablations, graded by each "
         "package’s own verifier", size=10.5, color=RGBColor(0xC9, 0xCF, 0xD9))
    text(s, 0.7, 4.12, 3.25, 1.1,
         "Passing a correct implementation proves little. Catching incorrect ones shows the "
         "tests actually test the feature.", size=11, color=ORANGE, bold=True)
    stats = [("5/5", "packages regenerated byte-identical (SHA-256 match)"),
             ("5/5", "Harbor NOP and ORACLE results reproduced on replay"),
             ("1", "baseline SHA shared by all five tasks"),
             ("0.113", "mean pairwise task similarity (max 0.289; threshold 0.5)"),
             ("2×", "reference graded twice per task, identical outcome"),
             ("152", "VeriForge’s own tests pass")]
    for i, (n, l) in enumerate(stats):
        col, row = i % 2, i // 2
        x, y = 4.45 + col * 2.58, 1.58 + row * 1.02
        box(s, x, y, 2.48, 0.9, fill=CARD, line=LINE)
        text(s, x + 0.15, y + 0.08, 2.2, 0.4, n, size=20, bold=True, color=BLUE, face=HEAD)
        text(s, x + 0.15, y + 0.47, 2.25, 0.4, l, size=9.5, color=GREY)
    text(s, 4.45, 4.7, 5.1, 0.6,
         "Counts: 102 feature-test cases (unique, per task); 7,488 regression-test cases "
         "(sum of the five pass_to_pass manifests, which overlap); 10 task-level Harbor runs.",
         size=9.5, color=MUTED)
    notes(s, "A test suite that passes the right answer is necessary but not enough. We broke "
             "each reference on purpose: 20 semantic mutants and 23 single-edit ablations. "
             "Every one was caught. On reproducibility: replay regenerated all five packages "
             "with identical SHA-256 hashes and Harbor reproduced the NOP and ORACLE results. "
             "Mean pairwise similarity is 0.113. Note the distinct counts: 102 feature-test "
             "cases, 7,488 regression-test cases summed across tasks, 152 tests of VeriForge "
             "itself, and 10 task-level Harbor runs.")


def s12_tech(s):
    clear_template_text(s)
    header(s, "Technologies used in the solution", "Built on open, reproducible tooling")
    groups = [("Factory core", BLUE,
               ["Python 3 (standard library)", "ast: static analysis", "git: pinned fetch, diff, apply",
                "pytest: suites and manifests"]),
              ("Execution", BLUE,
               ["Docker 29.5 (Colima, arm64)", "python:3.12-slim, digest-pinned",
                "no-network test containers", "non-root agent user"]),
              ("Harbor 0.25.0", ORANGE,
               ["separate Python 3.12.2 venv", "harbor task init", "harbor lint (default, ALL)",
                "harbor run: nop, oracle, probe"]),
              ("Product and AI", ORANGE,
               ["FastAPI + uvicorn dashboard", "CLI: veriforge generate / replay",
                "Anthropic provider path (claude-opus-5-5)", "LLM path unit-tested only, not used in this run"])]
    for i, (h, c, items) in enumerate(groups):
        x = 0.45 + i * 2.3
        box(s, x, 1.58, 2.18, 0.5, fill=c, radius=0.15)
        text(s, x, 1.58, 2.18, 0.5, h, size=13, bold=True, color=WHITE, face=HEAD,
             align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        for j, it in enumerate(items):
            y = 2.22 + j * 0.72
            box(s, x, y, 2.18, 0.62, fill=CARD, line=LINE)
            text(s, x + 0.14, y, 1.95, 0.62, it, size=10.5, color=INK,
                 anchor=MSO_ANCHOR.MIDDLE)
    notes(s, "The core is plain Python with the standard library and pytest. Execution is "
             "Docker with pinned images and networking disabled. Harbor 0.25.0 lives in its "
             "own virtualenv and is used through its CLI only. The Anthropic provider path "
             "exists and is unit-tested with a stubbed transport, but it was not used for the "
             "submitted dataset.")


def s13_cost(s):
    clear_template_text(s)
    header(s, "Estimated implementation cost", "Runs on a laptop with zero model-API spend")
    stats = [("$0", "model API spend for the submitted dataset",
              "offline-deterministic mode, 0 live model calls"),
             ("~28 min", "full factory run, end to end",
              "1,675 s: baseline, screening, 5 tasks, local proof, mutation, 15 Harbor runs"),
             ("~46 s", "per Harbor trial",
              "43–48 s across all 15 recorded runs"),
             ("85 MB", "task environment image",
              "one image shared by all five tasks")]
    for i, (n, a, b) in enumerate(stats):
        col, row = i % 2, i // 2
        x, y = 0.45 + col * 4.62, 1.6 + row * 1.72
        box(s, x, y, 4.48, 1.55, fill=CARD, line=LINE)
        text(s, x + 0.25, y + 0.18, 2.2, 0.6, n, size=30, bold=True,
             color=BLUE if i % 3 == 0 else ORANGE, face=HEAD)
        text(s, x + 2.5, y + 0.25, 1.85, 0.55, a, size=12.5, bold=True, color=INK)
        text(s, x + 0.25, y + 0.92, 4.05, 0.55, b, size=10.5, color=GREY)
    text(s, 0.45, 5.05, 9.1, 0.3,
         "Measured on Apple Silicon. Live LLM generation would add per-call API cost; it was "
         "not exercised, so it is not estimated here.", size=10, color=MUTED)
    notes(s, "Cost is measured, not estimated. The submitted run made no model API calls, so "
             "API spend was zero. The whole factory took about 28 minutes on a laptop, each "
             "Harbor trial about 46 seconds, and all tasks share one 85 MB image.")


def s14_deliverables(s):
    clear_template_text(s)
    header(s, "Hackathon requirements and deliverables",
           "Everything a judge needs to re-run and check it")
    items = [("Five Harbor task packages", "datasets/veriforge/click-feature-001…005"),
             ("Evidence run with readable report", "runs/harbor/harbor_…_57d9ac6c/REPORT.md"),
             ("Factory source, CLI and dashboard", "veriforge/  ·  web/ (/harbor)"),
             ("Requirement-by-requirement compliance", "HACKATHON_SUBMISSION.md"),
             ("Architecture and audit", "docs/ARCHITECTURE.md  ·  docs/AUDIT.md")]
    for i, (a, b) in enumerate(items):
        y = 1.6 + i * 0.74
        badge(s, 0.45, y + 0.04, 0.36, "✓", fill=GREEN, size=13)
        text(s, 0.98, y, 4.1, 0.3, a, size=12.5, bold=True, color=INK)
        text(s, 0.98, y + 0.31, 4.1, 0.3, b, size=9.5, color=BLUE, face=MONO, bold=True)
    box(s, 5.3, 1.6, 4.25, 3.7, fill=INK, radius=0.04)
    text(s, 5.52, 1.76, 3.9, 0.25, "REPRODUCE", size=10, bold=True, color=ORANGE, face=HEAD)
    cmds = [("make harbor-setup", "Harbor 0.25 in its own venv"),
            ("make harbor-lint", "static validation"),
            ("make harbor-nop harbor-oracle", "the 10 Harbor runs"),
            ("make harbor-replay", "byte-identical regeneration"),
            ("make harbor-generate", "whole factory (~28 min)"),
            ("make test", "152 VeriForge tests")]
    for i, (c, d) in enumerate(cmds):
        y = 2.1 + i * 0.52
        text(s, 5.52, y, 3.9, 0.25, "$ " + c, size=10.5, color=WHITE, face=MONO, bold=True)
        text(s, 5.52, y + 0.24, 3.9, 0.22, d, size=9.5, color=RGBColor(0xAE, 0xB6, 0xC2))
    notes(s, "Everything is in the repository: the five packages, the evidence run with its "
             "report, the factory, and a requirement-by-requirement compliance table. Each "
             "number in this deck can be re-derived with these make targets.")


def s15_limitations(s):
    clear_template_text(s)
    header(s, "Limitations and transparency", "What we validated, and what we do not claim")
    box(s, 0.45, 1.58, 4.45, 3.72, fill=CARD, line=LINE)
    text(s, 0.7, 1.75, 4.0, 0.3, "Validated by execution", size=14, bold=True, color=GREEN,
         face=HEAD)
    ok = ["Execution-based challenge generation and grading pipeline",
          "Candidate screening, selection and every accept/reject decision automated",
          "10/10 Harbor NOP/ORACLE runs, 43/43 mutants caught",
          "Byte-identical replay of all five packages"]
    for i, t in enumerate(ok):
        y = 2.2 + i * 0.74
        badge(s, 0.7, y + 0.02, 0.3, "✓", fill=GREEN, size=11)
        text(s, 1.15, y, 3.6, 0.65, t, size=11.5, color=INK)
    box(s, 5.1, 1.58, 4.45, 3.72, fill=ORANGE_TINT)
    text(s, 5.35, 1.75, 4.0, 0.3, "Not claimed", size=14, bold=True, color=ORANGE, face=HEAD)
    no = ["Dataset produced by the offline deterministic path: no live Anthropic API call",
          "Reference implementations and test strategies are five pre-written recipes",
          "Run on Apple Silicon (arm64) only; amd64 not verified",
          "Demonstrated on Click only, not Zod or JsonCpp",
          "Sandbox allows DNS by Harbor design; apt packages unpinned"]
    for i, t in enumerate(no):
        y = 2.2 + i * 0.6
        badge(s, 5.35, y + 0.02, 0.3, "!", fill=ORANGE, size=11)
        text(s, 5.8, y, 3.6, 0.58, t, size=11, color=INK)
    notes(s, "We want to be precise. What is validated is the execution-based pipeline that "
             "screens, packages and proves tasks. What we do not claim: the submitted dataset "
             "came from the offline deterministic path, with no live model call; the reference "
             "implementations and test strategies are pre-written recipes that the factory "
             "selects and verifies; we ran on Apple Silicon only; and only Click is supported "
             "today.")


def s16_conclusion(s):
    clear_template_text(s)
    header(s, "Conclusion and impact", "Proven by execution, not by assertion")
    box(s, 0.45, 1.55, 9.1, 1.2, fill=INK, radius=0.06)
    text(s, 0.75, 1.55, 8.5, 1.2,
         [[("From one verified source commit, VeriForge produces five independently solvable "
            "feature challenges and ", {}),
           ("proves each one through containerized execution.", {"color": ORANGE})]],
         size=16, bold=True, color=WHITE, face=HEAD, anchor=MSO_ANCHOR.MIDDLE)
    vals = [("AI coding agent evaluation", "Tasks with a known-solvable answer and a reward "
                                           "that moves only on the feature"),
            ("Software engineering benchmarks", "Real features in a real codebase, screened for "
                                                "novelty and distinctness"),
            ("Reproducible challenge datasets", "Pinned baseline, pinned images, byte-identical "
                                                "regeneration"),
            ("Reliable automated assessment", "Tests that catch broken implementations: 43/43")]
    for i, (a, b) in enumerate(vals):
        x = 0.45 + i * 2.3
        box(s, x, 2.98, 2.18, 1.82, fill=CARD, line=LINE)
        badge(s, x + 0.18, 3.13, 0.36, str(i + 1), fill=BLUE if i % 2 == 0 else ORANGE, size=11)
        text(s, x + 0.18, 3.6, 1.85, 0.45, a, size=12, bold=True, face=HEAD)
        text(s, x + 0.18, 4.07, 1.9, 0.7, b, size=10, color=GREY)
    text(s, 0.45, 5.0, 9.1, 0.3,
         "Next: live LLM synthesis through the same gates · amd64 runs · more "
         "languages · real agent evaluations on the dataset", size=10.5, color=MUTED)
    notes(s, "To close: from one verified commit, five independently solvable feature tasks, "
             "each proven by Harbor in containers. That is useful wherever you need to trust "
             "a coding task: agent evaluation, benchmarks, reproducible datasets and automated "
             "assessment. Next steps are live LLM synthesis through the same gates, amd64, and "
             "more languages.")


def main():
    prs = Presentation(str(SRC))
    slides = list(prs.slides)
    assert len(slides) == 17, len(slides)
    builders = [s01_title, s02_brief, s03_opportunity, s04_capabilities, s05_five_tasks,
                s06_pipeline, s07_repo_and_funnel, s08_dashboard, s09_harbor_arch,
                s10_validation, s11_reliability, s12_tech, s13_cost, s14_deliverables,
                s15_limitations, s16_conclusion]
    for fn, sl in zip(builders, slides):
        fn(sl)
    notes(slides[16], "Thank you. Happy to show the dashboard or re-run any Harbor task live.")
    prs.save(str(OUT))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
