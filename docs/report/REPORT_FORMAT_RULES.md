# Internship Evaluation Report — Format Rules (LaTeX)

**For the human:** give Claude this file **plus the student's existing/old report** (PDF/DOCX)
and, if available, the project repo and screenshots. Say: *"Read REPORT_FORMAT_RULES.md and
build the new internship report from this old report."*

**For Claude:** these rules describe the exact format of the SMVDU project evaluation report. Rebuild the given report's content into
this format using **LaTeX** (`pdflatex`). A complete worked example is `report.tex` in the same
folder as this file (Aniket Kundal / FoundIt) — copy its preamble and macros verbatim and only
replace the content.

---

## 1. Workflow

1. **Read the old report fully** (`pdftotext -layout`, or render pages with PyMuPDF if it is scanned).
   Extract: name, entry no., project title, organisation, mentor, dates, mode, tech stack,
   features, screenshots, challenges, learnings.
2. **If a project repo is given, read the code** (README, package files, models, routes,
   services, git log). Use it for real details: architecture, data model, API, implementation
   decisions, and *real* defects from commit history for the Testing chapter.
3. **Ask the user (one question round, AskUserQuestion) for anything missing** — never invent:
   - Certificate: image path, or leave a placeholder box?
   - Organisation for the *Company Profile* page (name, one-paragraph description, mentor, dates, mode).
   - Session line, e.g. `Session: 2026–27 (Odd)`.
   - Project title (if the old report only has a domain like "Full Stack Web Development").
   - Live URL / repo URL to cite.
4. Create an output subfolder (e.g. `<Root>/Internship Evaluation Report/`) with `report.tex`,
   `assets/` (copy screenshots + university logo there), and this `.md`.
5. Write the content (Section 4), build (Section 6), **render pages and look at them** (Section 7),
   fix, rebuild. Final file name: `Internship Report - <Student Name>.pdf`. Delete aux files.
6. Do **not** commit the report into the project repo.

---

## 2. Page & typography

| Property | Value |
|---|---|
| Class | `\documentclass[11pt,letterpaper,oneside]{report}` |
| Paper / margins | US Letter; left/right 1.15in, top/bottom 1in, footskip 0.5in |
| Body font | Palatino — `newpxtext,newpxmath` (load `lmodern` first so `\texttt` is Latin Modern Mono) |
| Line spacing | `\setstretch{1.18}`; paragraph indent 1.5em; no paragraph skip; justified |
| Code / identifiers | `\code{...}` = `\texttt{\small ...}` for file names, functions, env vars, statuses |
| Page numbers | Centred at bottom (`plain`). Title page unnumbered. Front matter **roman** (Certificate = i). Chapters restart at **arabic 1** |
| Bullets | `\textbullet`, leftmargin 1.4em, tight spacing; sentences in lists start lower-case and end with `;` … `; and` … `.` |
| Voice | First person, past tense, specific and factual ("I implemented…", "The fix was…"). British spelling (organisation, authorisation). Em dashes `---` |

### Heading styles

- **Chapter:** centred, bold, `\large`: `Chapter 1:  INTRODUCTION` (title upper-cased), with a
  full-width 0.6pt rule underneath, then 16pt space.
- **Section:** bold, normal size, left: `1.1  Background`.
- **Subsection:** *italic*, normal size: `3.5.1  Identity and Access`.
- **Front/back-matter page headings** (`\frontheading{Shown text}{TOC text}`): new page, centred
  bold `\large` text, full-width rule below. Mixed case for *Certificate, Acknowledgements,
  Company Profile, Abstract, Abbreviations and Nomenclature*; UPPER case for *TABLE OF CONTENTS,
  LIST OF FIGURES, LIST OF TABLES, REFERENCES, APPENDIX: LIST OF SOFT OUTPUTS*.
- Every chapter except the last ends with an unnumbered **Summary** section (`\chaptersummary`),
  which appears in the TOC at section level without a number.

### Figures & tables

- Figures numbered per chapter: `Figure 3.2: …` caption **below**, small font, centred, ending with a full stop.
- Tables numbered globally in **Roman numerals**, caption **above** in small caps:
  `TABLE I: DEVELOPMENT AND RUNTIME ENVIRONMENT` (write the caption in Title Case; small caps does the rest).
  Use `booktabs` (`\toprule/\midrule/\bottomrule`), `tabularx`, `\small`, bold header row, no vertical lines.
- Screenshots: `\includegraphics[width=0.9\textwidth]`, float `[htbp]`.
- Diagrams are drawn in **TikZ** with one palette: accent `#9C3D1F` (border/title text) on fill
  `#FBF1EC` for system parts; slate `#56677A` on `#EEF1F5` for external actors/services; diagram
  title in small bold accent colour above the drawing. **Use absolute coordinates** and keep
  total width ≤ ~15 cm. In `\foreach` lists wrap every label in braces (`3/{Browse, search}`),
  because `/` and `,` are separators.
- Always refer to every figure/table in the text before it ("Figure 3.1 shows…", "Table II lists…").

---

## 3. Document order (exact)

| # | Page | Notes |
|---|---|---|
| 0 | **Title page** (no number) | see layout below |
| i | **Certificate** | certificate image scaled to text width, *or* a dashed placeholder box; italic note at the page bottom: *"This certificate has been issued by the training organisation on completion of the internship, and is reproduced here as provided."* |
| ii | **Acknowledgements** | 2–3 paragraphs: mentor (bold name), department/organisation (bold), others. Ends right-aligned: **Name** / (Entry No.) |
| iii | **Company Profile** | 2–3 paragraphs: organisation (bold), what it does, website; the internship domain; mode, **dates**, mentor, and the student's role |
| iv | **Abstract** | one paragraph (~200–250 words): problem → system → tech → AI/key idea → outcome/live URL → "The report covers the requirements, design, testing, results, and future scope." Then `\noindent\textbf{Keywords:}` 6–9 keywords, alphabetical, comma-separated |
| v | **TABLE OF CONTENTS** | auto (`\tableofcontents`); front-matter entries bold with roman numbers, then chapters (bold, no dots) with sections/subsections dotted |
| vii | **LIST OF FIGURES** | auto |
| viii | **LIST OF TABLES** | auto |
| ix | **Abbreviations and Nomenclature** | centred two-column list, bold abbreviation + expansion, alphabetical |
| 1 | **Chapter 1: Introduction** | 1.1 Background · 1.2 Problem Statement · 1.3 Objectives (bullets) · 1.4 System Overview (+ **architecture figure 1.1**) · 1.5 Report Outline |
| | **Chapter 2: Requirement Specification** | 2.1 User Characteristics (bulleted roles) · 2.2 Functional Requirements (+ **use-case diagram**) · 2.3 Non-Functional Requirements · 2.4 Hardware and Software Environment (+ **Table I**) · 2.5 Dependencies, Constraints and Assumptions · Summary |
| | **Chapter 3: System Design and Implementation** | 3.1 Architecture / project structure · 3.2 Database Design (+ **data-model figure**) · 3.3 Data Flow (+ **level-1 DFD**) · 3.4 API / Functions (+ **Table II**) · 3.5 Notable Implementation Details with 3.5.x subsections (italic) for the 3–5 most interesting parts (screenshots/state diagrams allowed) · Summary |
| | **Chapter 4: Testing** | intro · 4.1 Test Approach (layers of testing) · 4.2 Test Cases and Results (+ **Table III**: Test case / Expected result / Status) · 4.3 Defects Found and Fixed (narrative: symptom → real cause → fix) · Summary |
| | **Chapter 5: Results and Discussion** | intro (+ live URL) · 5.1 The Delivered System (screenshots as figures, described in flowing text) · 5.2 Discussion (objectives met, the single most helpful decision, limitations) · Summary |
| | **Chapter 6: Conclusion and Future Scope** | 6.1 Conclusion · 6.2 Future Scope (no Summary) |
| | **REFERENCES** | IEEE style, numbered `[1]`…: `Org, \emph{Title}, Year. [Online]. Available: \url{...}` — official docs of every technology used |
| | **APPENDIX: LIST OF SOFT OUTPUTS** | bullets: source repo URL, live URL, builds/APKs, docs/README, this report |

Each chapter opens with a 1–3 sentence lead paragraph ("This chapter …"). Each Summary is 2–3
sentences and the last sentence points to the next chapter.

### Title page layout (centred, `\setstretch{1.3}`, fits on one page)

```
INTERNSHIP REPORT                                  (\LARGE bold)
<Project Title: two lines>                          (\Large bold)
by                                                  (italic)
STUDENT NAME                                        (bold, caps)
Entry No.: 23BCSxxx                                 (bold)
Submitted in partial fulfilment of the requirements for the award of the degree   (small italic)
of                                                  (small italic)
BACHELOR OF TECHNOLOGY                              (small bold)
in                                                  (small italic)
COMPUTER SCIENCE & ENGINEERING                      (small, regular)
[SMVDU logo, ~1.2in wide]
SHRI MATA VAISHNO DEVI UNIVERSITY, KATRA            (\Large bold)
(School of Computer Science & Engineering)          (bold)
JAMMU & KASHMIR – 182320                            (small bold)
Session: 2026–27 (Odd)                              (small bold)
```
Logo: `client/public/smvdu-logo.png` in the FoundIt repo, or
`https://smvdu.ac.in/wp-content/uploads/2023/08/cropped-logo-600-1.png`.

---

## 4. Content rules

- **Expand, don't copy.** An old short report (≈18 pages, 9 flat sections) becomes ≈30 pages in
  6 chapters. Map old sections: Executive Summary → Abstract; Introduction → 1.1–1.2;
  Internship Objectives → 1.3; Project/Work Done → Chapters 1.4, 3 and 5; Skills/Learnings/
  Key Takeaways → folded into 5.2 Discussion and 6.1 Conclusion; Challenges Faced → 4.3 Defects
  and 3.5 implementation details; Conclusion → 6.1.
- **Every fact must come from the old report, the code/repo, or the user.** No invented
  hardware specs, metrics, user counts, people or dates. Test cases must describe behaviour
  the code actually has; do not claim automated tests exist unless they do.
- Diagrams to draw (TikZ): system architecture, use-case diagram, data model (collections/
  tables with key fields and references), level-1 DFD, plus one state/sequence diagram for the
  core workflow if useful.
- Three tables minimum: I environment, II API/functions/modules and responsibilities,
  III representative test cases.
- Pronouns: use those the old report uses for the mentor; otherwise they/them or the name.

---

## 5. Required preamble & macros

Copy from the example `report.tex` (lines from `\documentclass` to `\begin{document}`). Key parts:

```latex
\usepackage[T1]{fontenc}\usepackage[utf8]{inputenc}
\usepackage{lmodern}\usepackage{newpxtext,newpxmath}\usepackage{microtype}
\usepackage[letterpaper,left=1.15in,right=1.15in,top=1in,bottom=1in,footskip=0.5in]{geometry}
\usepackage{setspace}\setstretch{1.18}
\usepackage{graphicx,xcolor,booktabs,tabularx,array,enumitem,titlesec,tocloft,chngcntr,tikz}
\usepackage[labelsep=colon]{caption}
\usetikzlibrary{positioning,arrows.meta,shapes.geometric,shapes.multipart,fit,calc,backgrounds}
\usepackage[hidelinks]{hyperref}\usepackage{xurl}\urlstyle{tt}

\counterwithout{table}{chapter}\renewcommand{\thetable}{\Roman{table}}
\DeclareCaptionFormat{ieeetable}{\textsc{#1#2#3}}
\captionsetup[table]{format=ieeetable,labelsep=colon,justification=centering,position=top}

\titleformat{\chapter}[block]{\normalfont\large\bfseries\filcenter}
  {Chapter \thechapter:\ \ }{0pt}{\MakeUppercase}[\vspace{3pt}{\titlerule[0.6pt]}]
\titleformat{\section}{\normalfont\normalsize\bfseries}{\thesection}{0.6em}{}
\titleformat{\subsection}{\normalfont\normalsize\itshape}{\thesubsection}{0.6em}{}

\newcommand{\frontheading}[2]{\clearpage\phantomsection\addcontentsline{toc}{chapter}{#2}%
  \begin{center}{\large\bfseries #1}\end{center}\vspace{-4pt}\noindent\rule{\textwidth}{0.6pt}\par\vspace{12pt}}
\newcommand{\chaptersummary}{\section*{Summary}\addcontentsline{toc}{section}{Summary}}
```
Plus the `tocloft` settings (bold chapter entries without leaders, centred UPPERCASE list
titles with a rule under them) — see the example file. TOC/LOF/LOT are wrapped in a group that
redefines `\cftafter...title` to add the rule. In the bibliography, suppress the default heading
with `\renewcommand{\chapter}[2]{}` inside a group and use `\frontheading{REFERENCES}{References}`.

Page-number switches: `\pagenumbering{roman}` right after the title page;
`\clearpage\pagenumbering{arabic}` before Chapter 1.

---

## 6. Build (Windows + MiKTeX)

```bash
pdflatex -interaction=nonstopmode -halt-on-error report.tex   # run 3× (TOC, LOF, LOT, refs)
```
Gotchas met on this machine:
- Missing packages → enable auto-install once: `initexmf --set-config-value "[MPM]AutoInstall=1"`,
  then re-run pdflatex until no "File `x.sty' not found" remains (one package per run).
- *"pdfTeX error (font expansion): auto expansion is only possible with scalable fonts"* → the
  font map is stale. A broken PATH entry makes `initexmf` crash, so run it with a clean PATH:
  `PATH="<MiKTeX>/miktex/bin/x64:/usr/bin:/c/Windows/system32" initexmf --mkmaps`.
- Write Python helper scripts to files (not inline `python -c`) when they contain LaTeX
  backslashes; shell quoting mangles them.
- After the final build: copy to `Internship Report - <Name>.pdf`, delete `.aux .log .toc .lof .lot .out`.

---

## 7. Verification checklist (render with PyMuPDF and actually look)

- [ ] Title page fits on **one** page and looks like the reference (big gaps, logo, centred).
- [ ] Front matter numbered i–ix; Chapter 1 starts at page 1; TOC page numbers match.
- [ ] Every chapter heading has the rule; every chapter 1–5 ends with Summary.
- [ ] No overlapping text/arrows in any TikZ diagram; nothing runs past the margins
      (check `Overfull \hbox` in the log — anything > 3pt must be fixed).
- [ ] Figures `n.m`, tables `I, II, III` with small-caps captions above.
- [ ] All URLs correct and current (e.g. live URL); no leftover old URLs.
- [ ] No `??` (undefined references) — `grep -c undefined report.log` is 0.
- [ ] Certificate page: image or placeholder + italic note.
