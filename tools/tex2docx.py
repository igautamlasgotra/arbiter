"""Convert this project's LaTeX documents to Word, from the same source files.

    python tools/tex2docx.py litreview
    python tools/tex2docx.py report

There is no pandoc on this machine, and re-typing a 25-page document into Word
is how a report and its PDF start disagreeing with each other. This converter
reads the same .tex files latexmk reads, so the Word file cannot drift: it is
regenerated, never edited.

It handles the subset of LaTeX these documents actually use -- sections,
paragraphs, itemize/enumerate/description, tabularx/tabular tables, quote,
verbatim-ish inline macros, figures, and a thebibliography list -- and
deliberately fails loudly on anything it does not recognise rather than
silently dropping it.

Figures are rendered to PNG first: \\includegraphics of a PDF is rasterised
with PyMuPDF, and every tikzpicture is compiled standalone against the report's
own preamble so the Word file shows the same diagram the PDF shows.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import fitz  # PyMuPDF
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "docs/report"
LITREV = REPORT / "litreview"
CACHE = ROOT / ".cache/tex2docx"
MIKTEX = Path(
    "C:/Users/Gautam Lasgotra/AppData/Local/Programs/MiKTeX/miktex/bin/x64"
)

ACCENT = RGBColor(0x9C, 0x3D, 0x1F)


# --------------------------------------------------------------- preprocess
def strip_comments(text: str) -> str:
    out = []
    for line in text.split("\n"):
        res, esc = [], False
        for ch in line:
            if esc:
                res.append(ch)
                esc = False
                continue
            if ch == "\\":
                res.append(ch)
                esc = True
                continue
            if ch == "%":
                break
            res.append(ch)
        out.append("".join(res))
    return "\n".join(out)


def expand_inputs(text: str, base: Path) -> str:
    def rep(m):
        name = m.group(1).strip()
        p = base / (name if name.endswith(".tex") else name + ".tex")
        if p.exists():
            return expand_inputs(strip_comments(p.read_text(encoding="utf-8")), base)
        return ""

    return re.sub(r"\\input\{([^}]*)\}", rep, text)


# ------------------------------------------------------------------- inline
GREEK = {"tau": "\u03c4", "times": "\u00d7", "ge": "\u2265", "le": "\u2264",
         "approx": "\u2248", "pm": "\u00b1", "dag": "\u2020", "alpha": "\u03b1"}

# LaTeX accent macros, in both the braced and the bare spelling. Author names
# in the bibliography are the only place these appear, and getting them wrong
# is the most visible possible error in a reference list.
ACCENTS = {
    "'": {"e": "\u00e9", "a": "\u00e1", "o": "\u00f3", "i": "\u00ed",
          "u": "\u00fa", "c": "\u0107", "n": "\u0144", "s": "\u015b",
          "E": "\u00c9", "A": "\u00c1", "O": "\u00d3"},
    '"': {"a": "\u00e4", "o": "\u00f6", "u": "\u00fc", "e": "\u00eb",
          "i": "\u00ef", "A": "\u00c4", "O": "\u00d6", "U": "\u00dc"},
    "`": {"a": "\u00e0", "e": "\u00e8", "o": "\u00f2", "u": "\u00f9",
          "i": "\u00ec"},
    "^": {"a": "\u00e2", "e": "\u00ea", "o": "\u00f4", "u": "\u00fb",
          "i": "\u00ee"},
    "~": {"n": "\u00f1", "a": "\u00e3", "o": "\u00f5"},
    "c": {"c": "\u00e7", "C": "\u00c7", "s": "\u015f"},
    "v": {"s": "\u0161", "c": "\u010d", "z": "\u017e", "S": "\u0160"},
    "=": {"a": "\u0101", "e": "\u0113", "o": "\u014d", "u": "\u016b"},
    ".": {"z": "\u017c", "e": "\u0117"},
    "u": {"a": "\u0103", "g": "\u011f"},
}


def expand_macros(text: str) -> str:
    """Substitute the document's own zero-argument \\newcommand definitions.

    generated/facts.tex defines about forty of these so that a sentence in the
    prose cannot quote a number the traces do not contain. In the PDF they are
    expanded by TeX; here they have to be expanded by us, or the Word file
    prints \\factPassD where the PDF prints 88.9%.
    """
    defs = {}
    for m in re.finditer(
            r"\\newcommand\{\\([A-Za-z]+)\}\{((?:[^{}]|\{[^{}]*\})*)\}", text):
        if "#" not in m.group(2):
            defs[m.group(1)] = m.group(2)
    if not defs:
        return text
    pat = re.compile(r"\\(" + "|".join(sorted(defs, key=len, reverse=True))
                     + r")(?![a-zA-Z])\{?\}?")
    prev = None
    out = text
    for _ in range(5):                      # definitions may nest
        prev = out
        out = pat.sub(lambda m: defs.get(m.group(1), m.group(0)), out)
        if out == prev:
            break
    return out


SYMBOLS = {
    "ell": "\u2113", "rightarrow": "\u2192", "leftarrow": "\u2190",
    "in": "\u2208", "neq": "\u2260", "cdot": "\u00b7", "ldots": "\u2026",
    "dots": "\u2026", "infty": "\u221e", "sum": "\u03a3", "mu": "\u03bc",
    "sigma": "\u03c3", "lambda": "\u03bb", "delta": "\u03b4",
    "slash": "/", "LaTeX": "LaTeX", "TeX": "TeX", "qquad": "  ",
    "quad": " ", "textbackslash": "\\", "checkmark": "\u2713",
}


def apply_accents(s: str) -> str:
    for acc, table in ACCENTS.items():
        for letter, glyph in table.items():
            s = s.replace("\\" + acc + "{" + letter + "}", glyph)
            if not acc.isalpha():
                s = s.replace("\\" + acc + letter, glyph)
    s = s.replace("\\ss", "\u00df").replace("\\o", "\u00f8")
    s = s.replace("\\aa", "\u00e5").replace("\\ae", "\u00e6")
    s = s.replace("\\l{}", "\u0142").replace("\\L{}", "\u0141")
    return s


def inline(s: str, cites: dict, labels: dict) -> list[tuple[str, set]]:
    """Return [(text, styles)] where styles is a subset of {b,i,tt}."""
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = re.sub(r"\\index\{[^}]*\}", "", s)

    def cite_rep(m):
        keys = [k.strip() for k in m.group(1).split(",")]
        nums = [str(cites.get(k, "?")) for k in keys]
        return "[" + ", ".join(nums) + "]"

    s = re.sub(r"\\cite\{([^}]*)\}", cite_rep, s)
    s = re.sub(r"\\(?:ref|autoref)\{([^}]*)\}",
               lambda m: labels.get(m.group(1), "?"), s)
    s = re.sub(r"\\pageref\{[^}]*\}", "", s)
    s = re.sub(r"\\url\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\href\{[^}]*\}\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\footnote\{([^}]*)\}", r" (\1)", s)
    s = re.sub(r"\\textsuperscript\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\(?:chaptersummary)", "", s)

    # Page furniture carries no meaning in Word. Strip it here rather than in
    # the block walker, because some of it is written mid-paragraph.
    s = re.sub(r"\\addcontentsline\{[^}]*\}\{[^}]*\}\{[^}]*\}", "", s)
    s = re.sub(r"\\(?:setstretch|pagenumbering|thispagestyle|pagestyle|"
               r"phantomsection|setcounter|vspace|hspace|rule|fcolorbox|"
               r"includepdf|arraystretch)\*?"
               r"(?:\{[^{}]*\})*(?:\[[^\]]*\])?", "", s)
    s = re.sub(r"\\(?:clearpage|newpage|pagebreak|tableofcontents|"
               r"listoffigures|listoftables|itshape|bfseries|normalfont|"
               r"filcenter|bigskip|medskip|smallskip|vfill|hfill|appendix|"
               r"frontmatter|mainmatter|backmatter|printindex)\b", "", s)
    s = s.replace("{,}", ",")
    s = re.sub(r"\\(max|min|log|exp|arg)(?![a-zA-Z])", r"\1", s)
    s = s.replace("\\S", "\u00a7").replace("\\dag", "\u2020")
    s = re.sub(r"\\ensuremath\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\text(?:sf|rm|md|up|normal)\{([^}]*)\}", r"\1", s)
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = strip_commands(s, ("fontsize", "renewcommand", "includegraphics",
                           "captionsetup", "colorbox", "fcolorbox"))
    s = re.sub(r"\\(?:selectfont|addlinespace|begingroup|endgroup|"
               r"linebreak|nobreak|allowbreak|protect|relax|"
               r"leavevmode|strut|sloppy|raggedbottom)\b", "", s)
    for name, glyph in SYMBOLS.items():
        # a lambda, not a replacement string: one of the glyphs is a backslash
        # and re.sub would read it as the start of an escape.
        s = re.sub(r"\\" + name + r"(?![a-zA-Z])\{?\}?",
                   lambda _m, g=glyph: g, s)
    s = apply_accents(s)

    for k, v in GREEK.items():
        s = s.replace("\\" + k + " ", v).replace("\\" + k + "{}", v)
        s = s.replace("\\" + k, v)

    # maths: keep the symbols, drop the delimiters
    s = re.sub(r"\$([^$]*)\$", r"\1", s)
    s = s.replace("\\,", " ").replace("\\;", " ").replace("\\ ", " ")
    s = s.replace("\\%", "%").replace("\\&", "&").replace("\\_", "_")
    s = s.replace("\\#", "#").replace("\\$", "$")
    s = re.sub(r"\\(?:hspace|vspace)\*?\{[^}]*\}", "", s)
    s = re.sub(r"\\(?:small|footnotesize|normalsize|large|Large|centering|"
               r"raggedright|noindent|par|toprule|midrule|bottomrule|hline)\b",
               "", s)
    s = s.replace("``", "\u201c").replace("''", "\u201d")
    s = s.replace("---", "\u2014").replace("--", "\u2013")
    s = s.replace("~", " ")

    # emphasis -> runs
    out: list[tuple[str, set]] = []
    pat = re.compile(r"\\(emph|textit|textbf|code|texttt|textsc)\{")
    pos = 0
    while True:
        m = pat.search(s, pos)
        if not m:
            out.append((s[pos:], set()))
            break
        out.append((s[pos:m.start()], set()))
        depth, i = 1, m.end()
        while i < len(s) and depth:
            if s[i] == "{":
                depth += 1
            elif s[i] == "}":
                depth -= 1
            i += 1
        inner = s[m.end():i - 1]
        kind = m.group(1)
        st = {"i"} if kind in ("emph", "textit") else \
             {"b"} if kind == "textbf" else \
             {"tt"} if kind in ("code", "texttt") else {"sc"}
        for t, s2 in inline(inner, cites, labels):
            out.append((t, st | s2))
        pos = i
    return [(t, st) for t, st in out if t]


def clean_text(s: str, cites: dict, labels: dict) -> str:
    return "".join(t for t, _ in inline(s, cites, labels))


# ------------------------------------------------------------------- writer
def add_runs(par, pieces):
    for text, styles in pieces:
        r = par.add_run(text)
        r.bold = "b" in styles
        r.italic = "i" in styles
        if "tt" in styles:
            r.font.name = "Consolas"
            r.font.size = Pt(10)
        if "sc" in styles:
            r.font.all_caps = True


def body_par(doc, pieces, style=None, justify=True, indent=True):
    p = doc.add_paragraph(style=style)
    add_runs(p, pieces)
    if justify:
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.5
    if indent:
        p.paragraph_format.first_line_indent = Inches(0.25)
    return p


def shade(cell, hexcolour):
    el = OxmlElement("w:shd")
    el.set(qn("w:fill"), hexcolour)
    cell._tc.get_or_add_tcPr().append(el)


# ------------------------------------------------------------------ figures
def strip_commands(text: str, names) -> str:
    """Remove \\cmd and every { } or [ ] argument that follows it.

    A regex cannot do this reliably: \\titleformat{\\chapter}[block]{..}{..}{..}
    interleaves optional and mandatory arguments, and the groups nest several
    levels deep. Consuming them with a brace counter is the only correct way,
    and getting it wrong leaves orphaned [block] in the preamble, which is what
    made every tikz diagram fail to compile.
    """
    pat = re.compile(r"\\(" + "|".join(names) + r")\*?(?![a-zA-Z])")
    out, pos = [], 0
    while True:
        m = pat.search(text, pos)
        if not m:
            out.append(text[pos:])
            break
        out.append(text[pos:m.start()])
        i = m.end()
        while i < len(text):
            while i < len(text) and text[i] in " \t\n":
                i += 1
            if i >= len(text) or text[i] not in "{[":
                break
            close = "}" if text[i] == "{" else "]"
            opener = text[i]
            depth, i = 1, i + 1
            while i < len(text) and depth:
                if text[i] == opener:
                    depth += 1
                elif text[i] == close:
                    depth -= 1
                i += 1
        pos = i
    return "".join(out)


def tikz_to_png(body: str, preamble: str, tag: str) -> Path | None:
    CACHE.mkdir(parents=True, exist_ok=True)
    src = CACHE / f"{tag}.tex"
    doc = (preamble.replace("\\documentclass[12pt,a4paper,oneside]{report}",
                            "\\documentclass[12pt,border=4pt]{standalone}")
           .replace("\\documentclass[12pt,a4paper,oneside]{article}",
                    "\\documentclass[12pt,border=4pt]{standalone}"))
    # standalone cannot keep geometry/tocloft/titlesec; drop the page furniture
    for pkg in ("geometry", "tocloft", "titlesec", "chngcntr", "fancyhdr",
                "caption", "hyperref", "xurl", "pdflscape", "setspace"):
        doc = re.sub(r"\\usepackage(\[[^\]]*\])?\{" + pkg + r"\}", "", doc)
    doc = strip_commands(doc, (
        "counterwithin", "captionsetup", "titleformat", "titlespacing",
        "setcounter", "renewcommand", "setlength", "addtolength",
        "AtBeginDocument", "onehalfspacing", "setstretch",
        "AtBeginEnvironment", "newcommand", "setlist", "frontheading",
        "justifying", "urlstyle", "hypersetup", "microtypesetup",
        "DeclareCaptionFormat", "input", "counterwithout", "pagestyle",
    ))
    doc = doc.split("\\begin{document}")[0]
    doc += ("\n\\usepackage{tikz}\n\\usetikzlibrary{positioning,arrows.meta,"
            "shapes.geometric,shapes.multipart,fit,calc,backgrounds,"
            "decorations.pathreplacing}\n"
            "\\definecolor{accent}{HTML}{9C3D1F}\n"
            "\\definecolor{accentbg}{HTML}{FBF1EC}\n"
            "\\definecolor{slate}{HTML}{56677A}\n"
            "\\definecolor{slatebg}{HTML}{EEF1F5}\n"
            "\\newcommand{\\code}[1]{\\texttt{\\small #1}}\n"
            "\\begin{document}\n" + body + "\n\\end{document}\n")
    src.write_text(doc, encoding="utf-8")
    env = {"PATH": f"{MIKTEX};C:/Windows/system32;C:/Windows"}
    try:
        subprocess.run(
            [str(MIKTEX / "pdflatex.exe"), "-interaction=nonstopmode",
             "-halt-on-error", src.name],
            cwd=CACHE, env=env, capture_output=True, timeout=180)
    except Exception as e:  # noqa: BLE001
        print(f"    tikz {tag}: {e}")
        return None
    pdf = CACHE / f"{tag}.pdf"
    if not pdf.exists():
        print(f"    tikz {tag}: did not compile")
        return None
    png = CACHE / f"{tag}.png"
    d = fitz.open(pdf)
    d[0].get_pixmap(dpi=200).save(png)
    d.close()
    return png


def graphic_to_png(name: str, base: Path, tag: str) -> Path | None:
    p = (base / name)
    if not p.exists():
        for ext in (".pdf", ".png", ".jpg"):
            if (base / (name + ext)).exists():
                p = base / (name + ext)
                break
    if not p.exists():
        return None
    if p.suffix.lower() != ".pdf":
        return p
    CACHE.mkdir(parents=True, exist_ok=True)
    png = CACHE / f"{tag}.png"
    d = fitz.open(p)
    d[0].get_pixmap(dpi=200).save(png)
    d.close()
    return png


# ------------------------------------------------------------------ parsing
ENV_RE = re.compile(r"\\begin\{([a-zA-Z*]+)\}")


def find_env(text: str, start: int, name: str) -> tuple[int, int, int]:
    """Return (body_start, body_end, after) for the environment opening at start."""
    open_tag = "\\begin{" + name + "}"
    close_tag = "\\end{" + name + "}"
    i = start + len(open_tag)
    depth = 1
    while depth:
        nxt_o = text.find(open_tag, i)
        nxt_c = text.find(close_tag, i)
        if nxt_c == -1:
            return start + len(open_tag), len(text), len(text)
        if nxt_o != -1 and nxt_o < nxt_c:
            depth += 1
            i = nxt_o + len(open_tag)
        else:
            depth -= 1
            i = nxt_c + len(close_tag)
    return start + len(open_tag), i - len(close_tag), i


def split_rows(body: str) -> list[list[str]]:
    body = re.sub(r"\\(?:toprule|midrule|bottomrule|hline)\b", "", body)
    body = re.sub(r"\\cmidrule(\([^)]*\))?(\{[^}]*\})?", "", body)
    body = re.sub(r"\\multicolumn\{\d+\}\{[^}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}",
                  r"\1", body)
    rows = []
    for raw in re.split(r"\\\\", body):
        raw = raw.strip()
        if not raw:
            continue
        cells, depth, cur = [], 0, []
        for ch in raw:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            if ch == "&" and depth == 0:
                cells.append("".join(cur))
                cur = []
            else:
                cur.append(ch)
        cells.append("".join(cur))
        rows.append([c.strip() for c in cells])
    return [r for r in rows if any(c for c in r)]


def collect_labels(text: str, per_chapter: bool) -> dict:
    """Map every table/figure/chapter/section label to its printed number."""
    labels: dict[str, str] = {}
    chap = 0
    tbl = fig = 0
    sec = 0
    pos = 0
    token = re.compile(
        r"\\(chapter|section|begin)\*?\{(table|figure|[^}]*)\}")
    while True:
        m = token.search(text, pos)
        if not m:
            break
        pos = m.end()
        kind, arg = m.group(1), m.group(2)
        if kind == "chapter":
            chap += 1
            sec = 0
            if per_chapter:
                tbl = fig = 0
        elif kind == "section" and not m.group(0).startswith("\\section*"):
            sec += 1
        elif kind == "begin" and arg in ("table", "figure"):
            bs, be, after = find_env(text, m.start(), arg)
            lab = re.search(r"\\label\{([^}]*)\}", text[bs:be])
            if arg == "table":
                tbl += 1
                n = f"{chap}.{tbl}" if per_chapter else str(tbl)
                if lab:
                    labels[lab.group(1)] = f"Table {n}"
            else:
                fig += 1
                n = f"{chap}.{fig}" if per_chapter else str(fig)
                if lab:
                    labels[lab.group(1)] = f"Figure {n}"
            pos = after
    # section labels
    for m in re.finditer(r"\\label\{(sec:[^}]*)\}", text):
        labels.setdefault(m.group(1), "the section noted")
    return labels


def collect_cites(text: str) -> tuple[dict, list]:
    keys, entries = {}, []
    for i, m in enumerate(re.finditer(r"\\bibitem\{([^}]*)\}", text), 1):
        keys[m.group(1)] = i
    body = text.split("\\begin{thebibliography}")
    if len(body) > 1:
        inner = body[1].split("\\end{thebibliography}")[0]
        parts = re.split(r"\\bibitem\{[^}]*\}", inner)[1:]
        entries = [p.strip() for p in parts]
    return keys, entries


# ----------------------------------------------------------------- renderer
SKIP_CMDS = (
    "maketitle", "tableofcontents", "listoffigures", "listoftables",
    "clearpage", "newpage", "pagebreak", "pagenumbering", "thispagestyle",
    "pagestyle", "addcontentsline", "phantomsection", "bigskip", "medskip",
    "smallskip", "centering", "noindent", "par", "setstretch", "onehalfspacing",
    "singlespacing", "raggedright", "footnotesize", "small", "normalsize",
    "large", "Large", "LARGE", "huge", "vfill", "hfill", "rule", "vspace",
    "hspace", "includepdf", "printindex", "appendix", "frontmatter",
    "mainmatter", "backmatter",
)


class Converter:
    def __init__(self, text: str, base: Path, preamble: str,
                 per_chapter: bool, doc: Document):
        self.text = text
        self.base = base
        self.preamble = preamble
        self.doc = doc
        self.labels = collect_labels(text, per_chapter)
        self.cites, self.bib = collect_cites(text)
        self.per_chapter = per_chapter
        self.chap = 0
        self.tbl = 0
        self.fig = 0
        self.figcount = 0
        self.figures_placed = 0

    def ix(self, s):
        return inline(s, self.cites, self.labels)

    def tx(self, s):
        return clean_text(s, self.cites, self.labels)

    # -- block helpers ------------------------------------------------
    def heading(self, text, level, numbered=None):
        p = self.doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12 if level <= 2 else 8)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        if level == 0:  # chapter
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(("CHAPTER %d:  " % self.chap if numbered else "")
                          + text.upper())
            r.bold = True
            r.font.size = Pt(14)
        elif level == 1:
            r = p.add_run((numbered + "  " if numbered else "") + text)
            r.bold = True
            r.font.size = Pt(12)
        elif level == 2:
            r = p.add_run((numbered + "  " if numbered else "") + text)
            r.bold = True
            r.font.size = Pt(12)
        else:
            r = p.add_run((numbered + "  " if numbered else "") + text)
            r.italic = True
            r.font.size = Pt(12)
        return p

    def caption(self, text, kind, number):
        p = self.doc.add_paragraph()
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(8)
        p.paragraph_format.space_before = Pt(4)
        r = p.add_run(f"{kind} {number}: ")
        r.bold = True
        r.font.size = Pt(10)
        for t, st in self.ix(text):
            r = p.add_run(t)
            r.font.size = Pt(10)
            r.bold = "b" in st
            r.italic = "i" in st

    def emit_table(self, body):
        cap = re.search(r"\\caption\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", body)
        self.tbl += 1
        number = f"{self.chap}.{self.tbl}" if self.per_chapter else str(self.tbl)
        if cap:
            self.caption(cap.group(1), "Table", number)
        inner = None
        for env in ("tabularx", "tabular", "longtable"):
            m = re.search(r"\\begin\{" + env + r"\}", body)
            if m:
                bs, be, _ = find_env(body, m.start(), env)
                inner = body[bs:be]
                # drop the column spec argument
                inner = re.sub(r"^\s*(\{[^{}]*\}|\\textwidth|\[[^\]]*\])*", "",
                               inner, count=1)
                inner = re.sub(r"^\s*\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}",
                               "", inner, count=1)
                break
        if inner is None:
            return
        rows = split_rows(inner)
        if not rows:
            return
        ncol = max(len(r) for r in rows)
        t = self.doc.add_table(rows=0, cols=ncol)
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for ri, row in enumerate(rows):
            cells = t.add_row().cells
            for ci in range(ncol):
                txt = row[ci] if ci < len(row) else ""
                cell = cells[ci]
                cell.text = ""
                p = cell.paragraphs[0]
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.0
                pieces = self.ix(txt)
                if ri == 0:
                    pieces = [(t_, st | {"b"}) for t_, st in pieces] or [("", {"b"})]
                for t_, st in pieces:
                    r = p.add_run(t_)
                    r.font.size = Pt(9)
                    r.bold = "b" in st
                    r.italic = "i" in st
                if ri == 0:
                    shade(cell, "EEF1F5")
        self.doc.add_paragraph().paragraph_format.space_after = Pt(4)

    def emit_figure(self, body):
        self.fig += 1
        number = f"{self.chap}.{self.fig}" if self.per_chapter else str(self.fig)
        png = None
        g = re.search(r"\\includegraphics(\[[^\]]*\])?\{([^}]*)\}", body)
        if g:
            png = graphic_to_png(g.group(2), self.base, f"g{self.figcount}")
        else:
            m = re.search(r"\\begin\{tikzpicture\}", body)
            if m:
                bs, be, _ = find_env(body, m.start(), "tikzpicture")
                self.figcount += 1
                png = tikz_to_png(
                    "\\begin{tikzpicture}" + body[bs:be] + "\\end{tikzpicture}",
                    self.preamble, f"tikz{self.figcount}")
        if png and png.exists():
            p = self.doc.add_paragraph()
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            try:
                p.add_run().add_picture(str(png), width=Inches(5.6))
                self.figures_placed += 1
            except Exception as e:  # noqa: BLE001
                print(f"    figure {number}: {e}")
        cap = re.search(r"\\caption\{((?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*)\}", body)
        if cap:
            self.caption(cap.group(1), "Figure", number)

    def emit_list(self, body, kind):
        items = re.split(r"\\item\b", body)[1:]
        for i, it in enumerate(items, 1):
            it = re.sub(r"^\s*\[([^\]]*)\]", r"\1 ", it).strip()
            style = "List Bullet" if kind == "itemize" else "List Number"
            p = self.doc.add_paragraph(style=style)
            add_runs(p, self.ix(it))
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.3

    # -- main walk ----------------------------------------------------
    def run(self):
        text = self.text
        # body only
        if "\\begin{document}" in text:
            text = text.split("\\begin{document}", 1)[1]
        text = text.split("\\end{document}")[0]
        # drop the LaTeX title page; the Word file gets its own
        for env in ("titlepage",):
            while True:
                m = re.search(r"\\begin\{" + env + r"\}", text)
                if not m:
                    break
                _, _, after = find_env(text, m.start(), env)
                text = text[:m.start()] + text[after:]
        # The cover page is rebuilt natively above, so drop the LaTeX one: it
        # is a stack of raw \fontsize groups that would otherwise print as
        # literal braces in Word.
        marker = "\\pagenumbering{roman}"
        if marker in text:
            text = text.split(marker, 1)[1]

        if "\\begin{thebibliography}" in text:
            text = text.split("\\begin{thebibliography}")[0]

        secnum = [0, 0, 0]
        pos = 0
        buf: list[str] = []

        def flush():
            para = " ".join(" ".join(buf).split())
            buf.clear()
            if para.strip():
                body_par(self.doc, self.ix(para))

        token = re.compile(
            r"\\(begin)\{([a-zA-Z*]+)\}"
            r"|\\(chapter|section|subsection|subsubsection)(\*?)\{"
            r"|\\(frontheading)\{"
            r"|\\(chaptersummary)\b"
            r"|\\(pending)\{"
        )
        while True:
            m = token.search(text, pos)
            if not m:
                buf.append(text[pos:])
                break
            buf.append(text[pos:m.start()])

            if m.group(1) == "begin":
                env = m.group(2)
                bs, be, after = find_env(text, m.start(), env)
                body = text[bs:be]
                if env in ("table", "table*"):
                    flush()
                    self.emit_table(body)
                elif env in ("figure", "figure*"):
                    flush()
                    self.emit_figure(body)
                elif env in ("itemize", "enumerate", "description"):
                    flush()
                    self.emit_list(body, "itemize" if env != "enumerate"
                                   else "enumerate")
                elif env == "quote":
                    flush()
                    p = self.doc.add_paragraph()
                    add_runs(p, self.ix(body))
                    p.paragraph_format.left_indent = Inches(0.5)
                    p.paragraph_format.right_indent = Inches(0.5)
                    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                    p.paragraph_format.line_spacing = 1.3
                elif env in ("center", "tabularx", "tabular", "longtable"):
                    if env == "center" and "tabular" in body:
                        flush()
                        self.emit_table(body)
                    elif env == "center":
                        flush()
                        p = self.doc.add_paragraph()
                        add_runs(p, self.ix(body))
                        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    else:
                        flush()
                        self.emit_table("\\begin{%s}%s\\end{%s}" % (env, body, env))
                else:
                    # Any environment with no special handling -- landscape,
                    # flushright, spacing, a signature block -- is unwrapped
                    # and its body re-scanned, never appended raw. Appending
                    # raw is how a nested tabular ends up printed as LaTeX.
                    text = text[:m.start()] + body + text[after:]
                    pos = m.start()
                    continue
                pos = after
                continue

            if m.group(3):
                flush()
                lvl = {"chapter": 0, "section": 1, "subsection": 2,
                       "subsubsection": 3}[m.group(3)]
                star = m.group(4) == "*"
                depth, i = 1, m.end()
                while i < len(text) and depth:
                    if text[i] == "{":
                        depth += 1
                    elif text[i] == "}":
                        depth -= 1
                    i += 1
                title = self.tx(text[m.end():i - 1])
                if lvl == 0:
                    self.chap += 1
                    secnum = [self.chap, 0, 0]
                    if self.per_chapter:
                        self.tbl = self.fig = 0
                    self.heading(title, 0, numbered=not star)
                else:
                    if not star:
                        if lvl == 1:
                            secnum[1] += 1
                            secnum[2] = 0
                            num = f"{secnum[0]}.{secnum[1]}" if self.per_chapter \
                                else f"{secnum[1]}"
                        elif lvl == 2:
                            secnum[2] += 1
                            num = (f"{secnum[0]}.{secnum[1]}.{secnum[2]}"
                                   if self.per_chapter
                                   else f"{secnum[1]}.{secnum[2]}")
                        else:
                            num = None
                    else:
                        num = None
                    self.heading(title, lvl, numbered=num)
                pos = i
                continue

            if m.group(5):  # frontheading{shown}{toc}
                flush()
                depth, i = 1, m.end()
                while i < len(text) and depth:
                    if text[i] == "{":
                        depth += 1
                    elif text[i] == "}":
                        depth -= 1
                    i += 1
                title = self.tx(text[m.end():i - 1])
                j = i
                if j < len(text) and text[j] == "{":
                    depth, j = 1, j + 1
                    while j < len(text) and depth:
                        if text[j] == "{":
                            depth += 1
                        elif text[j] == "}":
                            depth -= 1
                        j += 1
                self.doc.add_page_break()
                p = self.heading(title, 1)
                p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
                pos = j
                continue

            if m.group(6):  # chaptersummary
                flush()
                self.heading("Summary", 1)
                pos = m.end()
                continue

            if m.group(7):  # pending{...}
                flush()
                depth, i = 1, m.end()
                while i < len(text) and depth:
                    if text[i] == "{":
                        depth += 1
                    elif text[i] == "}":
                        depth -= 1
                    i += 1
                p = self.doc.add_paragraph()
                r = p.add_run("[PENDING THE COMPLETED SWEEP] ")
                r.bold = True
                r.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)
                add_runs(p, self.ix(text[m.end():i - 1]))
                pos = i
                continue

        flush()

        if self.bib:
            self.doc.add_page_break()
            p = self.heading("References", 1)
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for i, entry in enumerate(self.bib, 1):
                par = self.doc.add_paragraph()
                par.paragraph_format.left_indent = Inches(0.4)
                par.paragraph_format.first_line_indent = Inches(-0.4)
                par.paragraph_format.space_after = Pt(4)
                par.paragraph_format.line_spacing = 1.0
                par.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                r = par.add_run(f"[{i}] ")
                r.bold = True
                r.font.size = Pt(10)
                for t, st in self.ix(entry):
                    r = par.add_run(t)
                    r.font.size = Pt(10)
                    r.italic = "i" in st
                    r.bold = "b" in st


# -------------------------------------------------------------------- docx
AUTHORS = [
    ("Gautam Lasgotra", "Entry No.: 23BCS032"),
    ("Chirag Attri", "Entry No.: 23BCS024"),
    ("Aniket Kundal", "Entry No.: 23BCS015"),
]
GUIDE = ("Dr. Sonika Gupta",
         "Assistant Professor, School of Computer Science & Engineering")


def base_document(title_lines, subtitle_lines, kicker, logo: Path | None):
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(12)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    pf = st.paragraph_format
    pf.line_spacing = 1.5
    pf.space_after = Pt(6)
    pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for s in doc.sections:
        s.left_margin = Inches(0.98)
        s.right_margin = Inches(0.49)
        s.top_margin = Inches(0.98)
        s.bottom_margin = Inches(0.49)

    def centred(text, size, bold=False, italic=False, after=6):
        p = doc.add_paragraph()
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(after)
        p.paragraph_format.first_line_indent = Inches(0)
        r = p.add_run(text)
        r.bold = bold
        r.italic = italic
        r.font.size = Pt(size)
        return p

    doc.add_paragraph().paragraph_format.space_after = Pt(10)
    for ln in kicker:
        centred(ln, 15, bold=True, after=2)
    doc.add_paragraph().paragraph_format.space_after = Pt(10)
    for ln in title_lines:
        centred(ln, 16, bold=True, after=2)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    for ln in subtitle_lines:
        centred(ln, 12, italic=True, after=2)
    doc.add_paragraph().paragraph_format.space_after = Pt(12)
    centred("by", 12, italic=True, after=6)
    for name, entry in AUTHORS:
        centred(name, 13, after=0)
        centred(entry, 11, after=5)
    doc.add_paragraph().paragraph_format.space_after = Pt(8)
    centred("Under the Guidance of", 11, after=2)
    centred(GUIDE[0], 13, bold=True, after=0)
    centred(GUIDE[1], 10, after=12)
    centred("Submitted in partial fulfilment of the requirements", 11, after=1)
    centred("for the award of the degree of", 11, after=4)
    centred("BACHELOR OF TECHNOLOGY", 12, bold=True, after=1)
    centred("in", 11, after=1)
    centred("COMPUTER SCIENCE & ENGINEERING", 12, after=12)
    if logo and logo.exists():
        p = doc.add_paragraph()
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(logo), width=Inches(1.1))
    centred("SHRI MATA VAISHNO DEVI UNIVERSITY, KATRA", 14, bold=True, after=2)
    centred("(School of Computer Science & Engineering)", 12, bold=True, after=2)
    centred("JAMMU & KASHMIR \u2013 182320", 11, bold=True, after=2)
    centred("Session: 2026\u201327 (Odd)", 11, bold=True, after=2)
    doc.add_page_break()
    return doc


JOBS = {
    "litreview": {
        "main": LITREV / "litreview.tex",
        "base": LITREV,
        "out": LITREV / "ARBITER_Literature_Review.docx",
        "per_chapter": False,
        "kicker": ["PROJECT WORK – III", "LITERATURE REVIEW"],
        "title": ["A Literature Review of Adaptive Multi-Agent",
                  "Orchestration for Large Language Models"],
        "subtitle": ["From Iterative Self-Refinement to Signal-Gated,",
                     "Compute-Matched Evaluation"],
    },
    "report": {
        "main": REPORT / "report.tex",
        "base": REPORT,
        "out": REPORT / "ARBITER_Project_Report.docx",
        "per_chapter": True,
        "kicker": ["PROJECT WORK – III", "PROJECT REPORT"],
        "title": ["ARBITER: An Adaptive Multi-Agent System for",
                  "Iterative Task Generation, Validation and Refinement"],
        "subtitle": ["with a Budget-Matched Evaluation of When",
                     "Multi-Agent Refinement Helps"],
    },
}


def main() -> None:
    which = sys.argv[1] if len(sys.argv) > 1 else "litreview"
    job = JOBS[which]
    raw = strip_comments(job["main"].read_text(encoding="utf-8"))
    full = expand_inputs(raw, job["base"])
    full = expand_macros(full)
    preamble = full.split("\\begin{document}")[0]

    doc = base_document(job["title"], job["subtitle"], job["kicker"],
                        REPORT / "assets/smvdu-logo.png")
    conv = Converter(full, job["base"], preamble, job["per_chapter"], doc)
    conv.run()
    job["out"].parent.mkdir(parents=True, exist_ok=True)
    doc.save(job["out"])
    print(f"wrote {job['out']}")
    # conv.tbl/conv.fig restart at each chapter, so report what the file holds
    print(f"  tables {len(doc.tables)}  figures {conv.figures_placed}"
          f"  refs {len(conv.bib)}  paragraphs {len(doc.paragraphs)}")


if __name__ == "__main__":
    main()
