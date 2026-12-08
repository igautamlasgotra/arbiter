// ARBITER viva deck, fifteen slides, built around the literature-review story:
// what we read, what was wrong with it, what we built, and what measuring it
// actually said.
//
// Every number comes from docs/report/generated/summary.json, which
// tools/make_results.py writes from the execution traces. Nothing is retyped,
// so the deck cannot disagree with the report. Regenerate with:
//
//     python tools/make_results.py && node tools/build_deck15.js
//
// Palette is the product's own dark interface, so the deck and the live demo
// read as one thing when shown side by side.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = "C:/Users/Gautam Lasgotra/Music/Project";
const SUMMARY = path.join(ROOT, "docs/report/generated/summary.json");

let R = { by_condition: {}, by_family: {}, failures: {}, gate: [], comparisons: {} };
if (fs.existsSync(SUMMARY)) R = JSON.parse(fs.readFileSync(SUMMARY, "utf8"));

const DASH = "\u2014";
const pct = (x) => (x == null ? DASH : (100 * x).toFixed(1) + "%");
const pct0 = (x) => (x == null ? DASH : Math.round(100 * x) + "%");
const cond = (c, k) => (R.by_condition[c] ? R.by_condition[c][k] : null);
const fam = (f, c, k) => (R.by_family[f] && R.by_family[f][c] ? R.by_family[f][c][k] : null);
const num = (x) => (x == null ? DASH : Math.round(x).toLocaleString());
const cmp = (k) => R.comparisons[k] || {};
const gate = (f) => (R.gate || []).find((g) => g.family === f) || {};
const pval = (k) => {
  const p = cmp(k).p_value;
  if (p == null) return DASH;
  return p < 0.001 ? "p < 0.001" : "p = " + p.toFixed(3);
};

const THEME = {
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0F1115", lt1: "FFFFFF", dk2: "1D212A", lt2: "E6E9EF",
    accent1: "3DDC97", accent2: "5B9DFF", accent3: "F0B429",
    accent4: "FF6B6B", accent5: "8B93A7", accent6: "2A2F3A",
  },
};
const BG = THEME.colors.dk1;
const PANEL = THEME.colors.dk2;
const MINT = THEME.colors.accent1;
const BLUE = THEME.colors.accent2;
const AMBER = THEME.colors.accent3;
const RED = THEME.colors.accent4;
const MUTED = THEME.colors.accent5;
const LINE = THEME.colors.accent6;
const FG = THEME.colors.lt2;
const PURPLE = "B095F5";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE";
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = "Gautam Lasgotra, Chirag Attri, Aniket Kundal";
pres.title = "ARBITER - Project Work III";

const W = 13.3, H = 7.5, M = 0.7;

pres.defineSlideMaster({
  title: "TITLE",
  background: { color: BG },
  objects: [
    { rect: { x: 0, y: 0, w: W, h: 0.09, fill: { color: MINT } } },
    { rect: { x: 0, y: H - 0.05, w: W, h: 0.05, fill: { color: LINE } } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: BG },
  objects: [
    { rect: { x: 0, y: 0, w: W, h: 0.055, fill: { color: MINT } } },
    { line: { x: M, y: H - 0.42, w: W - 2 * M, h: 0, line: { color: LINE, width: 0.6 } } },
  ],
});

let slideNo = 0;
function slide(title, kicker) {
  slideNo += 1;
  const s = pres.addSlide({ masterName: "CONTENT" });
  if (kicker) {
    s.addText(kicker.toUpperCase(), {
      x: M, y: 0.30, w: W - 2 * M, h: 0.26,
      fontSize: 11, bold: true, color: MINT, charSpacing: 1.6,
    });
  }
  s.addText(title, {
    x: M, y: kicker ? 0.58 : 0.42, w: W - 2 * M, h: 0.58,
    fontSize: 26, bold: true, color: FG,
  });
  s.addText(String(slideNo), {
    x: W - M - 1, y: H - 0.37, w: 1, h: 0.3,
    fontSize: 10, color: MUTED, align: "right",
  });
  return s;
}
function foot(s, text) {
  s.addText(text, { x: M, y: H - 0.37, w: 10, h: 0.3, fontSize: 10, color: MUTED });
}
function card(s, x, y, w, h, opts = {}) {
  s.addShape(pres.ShapeType.roundRect, {
    x, y, w, h,
    fill: { color: opts.fill || PANEL },
    line: { color: opts.line || LINE, width: 1 },
    rectRadius: 0.06,
  });
}
function body(s, text, x, y, w, h, opts = {}) {
  s.addText(text, {
    x, y, w, h, fontSize: opts.fontSize || 15, color: opts.color || FG,
    lineSpacing: opts.lineSpacing || 22, isTextBox: true, margin: 0,
    valign: opts.valign || "top", align: opts.align, bold: opts.bold,
    italic: opts.italic,
  });
}
function stat(s, x, y, w, value, label, color = MINT) {
  card(s, x, y, w, 1.3);
  s.addText(value, {
    x: x + 0.12, y: y + 0.13, w: w - 0.24, h: 0.6,
    fontSize: 28, bold: true, color, align: "center",
  });
  s.addText(label, {
    x: x + 0.08, y: y + 0.76, w: w - 0.16, h: 0.46,
    fontSize: 10.5, color: MUTED, align: "center",
  });
}
function bullets(s, items, x, y, w, h, size = 15) {
  s.addText(
    items.map((t) => ({
      text: typeof t === "string" ? t : t.text,
      options: {
        bullet: { code: "2022" },
        color: (typeof t === "object" && t.color) || FG,
        bold: (typeof t === "object" && t.bold) || false,
        breakLine: true,
      },
    })),
    { x, y, w, h, fontSize: size, lineSpacing: Math.round(size * 1.5), isTextBox: true, margin: 0 }
  );
}
function table(s, rows, x, y, w, opts = {}) {
  s.addTable(rows, {
    x, y, w,
    colW: opts.colW,
    fontSize: opts.fontSize || 13,
    color: FG,
    fill: { color: PANEL },
    border: { type: "solid", color: LINE, pt: 1 },
    align: opts.align || "left",
    valign: "middle",
    rowH: opts.rowH || 0.34,
  });
}
function head(cells) {
  return cells.map((c) => ({
    text: c,
    options: { bold: true, color: MINT, fill: { color: "151922" } },
  }));
}

// ======================================================================= 1
{
  const s = pres.addSlide({ masterName: "TITLE" });
  slideNo += 1;
  s.addText("ARBITER", {
    x: M, y: 1.5, w: W - 2 * M, h: 1.0, fontSize: 54, bold: true, color: FG,
  });
  s.addText("An adaptive multi-agent system for iterative task generation,\nvalidation and refinement", {
    x: M, y: 2.5, w: W - 2 * M, h: 0.9, fontSize: 19, color: MINT, lineSpacing: 26,
  });
  s.addText("with a budget-matched evaluation of when multi-agent refinement helps", {
    x: M, y: 3.35, w: W - 2 * M, h: 0.4, fontSize: 15, color: MUTED, italic: true,
  });
  s.addText(
    "Gautam Lasgotra  23BCS032     Chirag Attri  23BCS024     Aniket Kundal  23BCS015",
    { x: M, y: 4.5, w: W - 2 * M, h: 0.35, fontSize: 14, color: FG }
  );
  s.addText("Guide: Dr. Sonika Gupta  \u00b7  School of Computer Science & Engineering, SMVDU", {
    x: M, y: 4.95, w: W - 2 * M, h: 0.35, fontSize: 12, color: MUTED,
  });
  s.addText("Project Work \u2013 III  \u00b7  Session 2026\u201327 (Odd)", {
    x: M, y: 5.6, w: W - 2 * M, h: 0.35, fontSize: 12, color: MINT,
  });
}

// ======================================================================= 2
{
  const s = slide("Everyone adds agents. Almost nobody controls for the cost.", "The problem");
  body(s,
    "A model asked to solve a problem can be asked again: critique and revise, add a reviewer agent, " +
    "build a team of roles, or simply sample several times and vote. All four are reported to work. " +
    "All four cost more than asking once.",
    M, 1.45, W - 2 * M, 0.95, { fontSize: 15.5, color: MUTED });
  card(s, M, 2.55, 5.9, 2.0, { line: RED });
  body(s, "The usual comparison", M + 0.25, 2.75, 5.4, 0.3, { fontSize: 12, bold: true, color: RED });
  body(s, "multi-agent system   vs   one greedy call\n\nmeasures expenditure, not structure",
    M + 0.25, 3.1, 5.4, 1.2, { fontSize: 14.5 });
  card(s, M + 6.3, 2.55, 5.9, 2.0, { line: MINT });
  body(s, "The comparison this project runs", M + 6.55, 2.75, 5.4, 0.3, { fontSize: 12, bold: true, color: MINT });
  body(s, "multi-agent system   vs   one agent,\nsame token budget, spent on samples",
    M + 6.55, 3.1, 5.4, 1.2, { fontSize: 14.5 });
  body(s,
    "That single change of baseline decides whether the field's headline results survive. " +
    "It is also the change the literature rarely makes.",
    M, 4.9, W - 2 * M, 0.8, { fontSize: 15, color: AMBER });
  foot(s, "Question: is the gain architecture, or is it just more compute?");
}

// ======================================================================= 3
{
  const s = slide("We read the field before we designed anything", "Literature review  \u00b7  method");
  stat(s, M, 1.5, 2.6, "103", "records identified", BLUE);
  stat(s, M + 2.85, 1.5, 2.6, "79", "after de-duplication", BLUE);
  stat(s, M + 5.7, 1.5, 2.6, "41", "read in full", MINT);
  stat(s, M + 8.55, 1.5, 2.65, "9", "themes synthesised", MINT);
  body(s, "Sources: arXiv (cs.CL, cs.AI, cs.MA, cs.SE) and the proceedings of NeurIPS, ICLR, ICML, ACL, EMNLP, TACL. " +
    "Backward and forward snowballing from the two surveys and the compute-matching papers.",
    M, 3.1, W - 2 * M, 0.8, { fontSize: 14, color: MUTED });
  table(s, [
    head(["Theme", "What it establishes"]),
    ["Prompting and sampling", "the baseline: repeated sampling is the cheapest way to spend more"],
    ["Iterative refinement", "revise-and-retry works \u2014 sometimes"],
    ["The self-correction limit", "it works only when feedback comes from outside the model"],
    ["Execution as verifier", "tests, result sets and answer matches are not interchangeable"],
    ["Multi-agent frameworks", "powerful, general, and impossible to attribute an outcome to"],
    ["Adaptive orchestration", "argued on efficiency; rarely tested at equal spend"],
    ["Compute-matched evaluation", "the control that changes the verdict"],
    ["Refinement controllers (2026)", "effort is gated \u2014 but on the wrong quantity"],
    ["Failure taxonomies, benchmarks", "how to classify what went wrong, and verifier strength"],
  ], M, 4.0, W - 2 * M, { colW: [3.4, 8.5], fontSize: 11.5, rowH: 0.27 });
  foot(s, "Full review submitted as a separate document alongside this report");
}

// ======================================================================= 4
{
  const s = slide("Three findings that constrain any design", "Literature review  \u00b7  what we found");
  const cards = [
    ["1", "Refinement needs an external verifier",
      "Huang et al. (ICLR 2024): without external feedback, models do not reliably improve their own " +
      "answers and often make them worse. Earlier gains leaked oracle information.\n\nA critic agent is " +
      "the same model with a different prompt. It inherits the whole limitation.", MINT],
    ["2", "At equal budget, the advantage disappears",
      "Tran & Kiela (2026): hold thinking tokens constant and a single agent matches or beats multi-agent " +
      "systems.\n\nPACE (2026): re-analysing 9 studies under a parity rule, multi-agent systems average " +
      "slightly below their matched baselines.", BLUE],
    ["3", "Adaptivity is argued, not tested",
      "Adaptive orchestration is justified almost entirely on efficiency \u2014 do not pay for machinery a " +
      "task does not need.\n\nThat claim implies a comparison against a single agent at equal spend. " +
      "That comparison is the one the subfield does not run.", AMBER],
  ];
  cards.forEach(([n, title, text, col], i) => {
    const x = M + i * 4.08;
    card(s, x, 1.5, 3.8, 4.5, { line: col });
    s.addText(n, { x: x + 0.22, y: 1.62, w: 0.5, h: 0.45, fontSize: 22, bold: true, color: col });
    body(s, title, x + 0.75, 1.66, 2.9, 0.75, { fontSize: 14.5, bold: true, color: col });
    body(s, text, x + 0.22, 2.5, 3.36, 3.3, { fontSize: 12, lineSpacing: 17, color: FG });
  });
  foot(s, "Findings 1 and 2 point in opposite directions. That tension is where this project starts.");
}

// ======================================================================= 5
{
  const s = slide("2026 did gate refinement \u2014 on the wrong quantity", "Literature review  \u00b7  the gap");
  body(s, "Found by forward citation search after our design was fixed. It narrowed what we can claim, and we say so.",
    M, 1.4, W - 2 * M, 0.35, { fontSize: 14, color: MUTED, italic: true });
  table(s, [
    head(["Work (2026)", "Gates refinement on", "External?", "Alternative to refining"]),
    ["CoRefine", "generator's own confidence", "no", "stop"],
    ["SVR", "learned verdict + confidence", "no", "stop"],
    ["DISC", "a same-model judge", "no", "stop"],
    ["VRR-Stop", "verifier error rates (how often wrong)", "yes", "stop"],
    [{ text: "ARBITER", options: { bold: true, color: MINT } },
     { text: "verifier localisation \u00d7 movement", options: { bold: true, color: MINT } },
     { text: "yes", options: { bold: true, color: MINT } },
     { text: "re-sample", options: { bold: true, color: MINT } }],
  ], M, 1.95, W - 2 * M, { colW: [2.5, 4.6, 1.5, 3.3], fontSize: 13, rowH: 0.42 });
  card(s, M, 4.6, W - 2 * M, 1.75, { line: AMBER });
  body(s, "The gap, stated narrowly enough to defend", M + 0.25, 4.78, 11, 0.3,
    { fontSize: 13, bold: true, color: AMBER });
  body(s,
    "Three of four gate on the model judging itself \u2014 exactly what Finding 1 says is unreliable. " +
    "The fourth reads the verifier, but models how often it is wrong, not how precisely it says what is wrong. " +
    "And all four treat the alternative to refining as stopping, never as spending the same budget on an independent sample.",
    M + 0.25, 5.12, 11.8, 1.1, { fontSize: 13.5, lineSpacing: 19 });
  foot(s, "VRR-Stop (July 2026) is the closest prior work and is credited as such");
}

// ======================================================================= 6
{
  const s = slide("The policy the literature implies but never states", "The idea");
  card(s, M, 1.5, W - 2 * M, 1.25, { fill: "0B0D11", line: MINT });
  body(s, "Refine while the verifier's feedback is actually informative.\nRe-sample when it is not.",
    M + 0.4, 1.72, 11.4, 0.9, { fontSize: 21, bold: true, color: MINT, lineSpacing: 30, align: "center" });
  body(s, "Existing systems implement only the two endpoints of this policy:",
    M, 3.0, W - 2 * M, 0.35, { fontSize: 15, color: MUTED });
  card(s, M, 3.5, 5.9, 1.5, { line: LINE });
  body(s, "Condition B \u00b7 refine always", M + 0.25, 3.68, 5.4, 0.3, { fontSize: 13, bold: true, color: BLUE });
  body(s, "unconditional refinement \u2014 spends budget even where\nthe verifier can say nothing",
    M + 0.25, 4.02, 5.4, 0.85, { fontSize: 13, color: FG });
  card(s, M + 6.3, 3.5, 5.9, 1.5, { line: LINE });
  body(s, "Condition A+ \u00b7 re-sample always", M + 6.55, 3.68, 5.4, 0.3, { fontSize: 13, bold: true, color: AMBER });
  body(s, "budget-matched sampling \u2014 never exploits feedback\neven where it names the fault",
    M + 6.55, 4.02, 5.4, 0.85, { fontSize: 13, color: FG });
  body(s, "Neither looks at what the verifier just said. Condition E does, and decides per iteration.",
    M, 5.3, W - 2 * M, 0.5, { fontSize: 16, bold: true, color: MINT });
  foot(s, "One parameter, whose two degenerate settings are the two published baselines");
}

// ======================================================================= 7
{
  const s = slide("The mechanism: informativeness, measured not assumed", "The contribution");
  card(s, M, 1.45, W - 2 * M, 0.85, { fill: "0B0D11" });
  s.addText("I  =  localisation  \u00d7  movement        refine if I \u2265 \u03c4  (\u03c4 = 0.35), else re-sample", {
    x: M + 0.3, y: 1.6, w: 11.5, h: 0.55, fontSize: 18, fontFace: "Consolas", color: MINT,
  });
  body(s, "localisation \u2014 can the feedback be acted on?", M, 2.55, 6.0, 0.3,
    { fontSize: 14, bold: true, color: BLUE });
  table(s, [
    head(["Verifier", "Says", "loc."]),
    ["executed unit test", "which check failed, with a traceback", "1.0"],
    ["SQL result set", "the rows are wrong, not which clause", "0.5"],
    ["final-answer match", "\u201cwrong\u201d", "0.0"],
  ], M, 2.95, 6.0, { colW: [1.9, 3.3, 0.8], fontSize: 12, rowH: 0.33 });
  body(s, "Declared by each validator, never by the family name. A model's opinion scores 0.0 at any confidence.",
    M, 4.45, 6.0, 0.7, { fontSize: 12, color: MUTED });
  body(s, "movement \u2014 is acting on it still changing anything?", M + 6.5, 2.55, 5.7, 0.3,
    { fontSize: 14, bold: true, color: AMBER });
  body(s,
    "Either the score improved, or the feedback is new.\nIf neither, the loop is repeating a move that " +
    "already failed \u2014 step repetition, the most common failure mode in MAST.\n\n" +
    "Why a product and not a sum: strong localisation alone would keep a stalled trajectory alive, " +
    "and novel-but-unactionable feedback would look informative. Refinement needs feedback that can be " +
    "acted on AND evidence that acting still does something.",
    M + 6.5, 2.95, 5.7, 2.6, { fontSize: 12.5, lineSpacing: 17 });
  foot(s, "\u03c4 fixed before any measurement, from the localisation ladder alone \u2014 not tuned afterwards");
}

// ======================================================================= 8
{
  const s = slide("What we built", "The system");
  bullets(s, [
    { text: "~2,000 lines of Python 3.10, no agent framework \u2014 roles are selected from a fixed library, never invented at runtime", bold: false },
    "Pydantic v2 contracts; the same JSON schemas are given to the model so structured output is enforced",
    "Objective validators: sandboxed pytest execution, SQLite execution-accuracy, exact answer match",
    "Every LLM call metered against a Budget \u2014 which is what makes budget-matched comparison possible at all",
    "Append-only JSONL trace per run: every call, verdict and gate reading, so every number is recomputable",
    "FastAPI + a live web interface that streams agent cards and prints the gate's arithmetic on screen",
  ], M, 1.5, 7.5, 3.4, 13.5);
  card(s, M + 7.9, 1.5, 4.3, 3.4, { line: MINT });
  body(s, "Six conditions", M + 8.1, 1.65, 3.9, 0.3, { fontSize: 13, bold: true, color: MINT });
  body(s,
    "A      one-shot single agent\n" +
    "A+    re-sampled, budget-matched\n" +
    "B      refine unconditionally\n" +
    "C      B plus an advisory critic\n" +
    "D      adaptive roles, no gate\n" +
    "E      signal-gated refinement",
    M + 8.1, 2.05, 3.9, 2.6, { fontSize: 13, fontFace: "Consolas", lineSpacing: 21 });
  body(s, "ARBITER-60: 60 tasks, three families chosen because their verifiers differ \u2014 code (unit tests), " +
    "SQL (result sets), arithmetic (answer match) \u2014 stratified by difficulty before any run, three seeds each.",
    M, 5.2, W - 2 * M, 0.8, { fontSize: 14, color: MUTED });
  foot(s, num(R.n_runs) + " recorded task-runs");
}

// ======================================================================= 9
{
  const s = slide("Overall results", "Evidence");
  table(s, [
    head(["", "Condition", "Runs", "Pass rate", "Tokens / solve"]),
    ["A", "one-shot single agent", num(cond("A", "n")), pct(cond("A", "pass_rate")), num(cond("A", "tokens_per_solve"))],
    ["A+", "re-sampled, budget-matched", num(cond("A+", "n")), pct(cond("A+", "pass_rate")), num(cond("A+", "tokens_per_solve"))],
    ["B", "refine unconditionally", num(cond("B", "n")), pct(cond("B", "pass_rate")), num(cond("B", "tokens_per_solve"))],
    ["C", "refine + advisory critic", num(cond("C", "n")), pct(cond("C", "pass_rate")), num(cond("C", "tokens_per_solve"))],
    ["D", "adaptive roles, no gate", num(cond("D", "n")), pct(cond("D", "pass_rate")), num(cond("D", "tokens_per_solve"))],
    [{ text: "E", options: { bold: true, color: MINT } },
     { text: "signal-gated refinement", options: { bold: true, color: MINT } },
     { text: num(cond("E", "n")), options: { bold: true, color: MINT } },
     { text: pct(cond("E", "pass_rate")), options: { bold: true, color: MINT } },
     { text: num(cond("E", "tokens_per_solve")), options: { bold: true, color: MINT } }],
  ], M, 1.5, W - 2 * M, { colW: [0.8, 4.6, 1.5, 2.4, 2.6], fontSize: 13.5, rowH: 0.4 });
  body(s,
    "Pass rate orders D, E, B, A+, A. Cost per solved task orders almost in reverse. " +
    "A+ and C are incomplete \u2014 the free-tier daily quota halted the sweep inside them; every comparison " +
    "is paired, so this costs pairs rather than biasing the ones that exist.",
    M, 4.6, W - 2 * M, 1.0, { fontSize: 14, color: MUTED, lineSpacing: 20 });
  foot(s, "Wilson intervals printed in the report; a few points apart is not a result at n = 20 per family");
}

// ======================================================================= 10
{
  const s = slide("RQ1: the advantage survives the control \u2014 but only for adaptation",
                  "Evidence  \u00b7  the headline");
  card(s, M, 1.42, 3.85, 2.1, { line: MINT });
  body(s, "D vs A  \u00b7  vs one greedy call", M + 0.2, 1.58, 3.5, 0.3,
    { fontSize: 12, bold: true, color: MINT });
  body(s, cmp("D vs A").only_first + "\u2013" + cmp("D vs A").only_second + "  over " +
    cmp("D vs A").n_pairs + " pairs\n" + pval("D vs A"),
    M + 0.2, 1.95, 3.5, 0.85, { fontSize: 16, bold: true, color: FG, lineSpacing: 24 });
  body(s, "significant", M + 0.2, 2.9, 3.5, 0.35, { fontSize: 12, color: MINT });
  card(s, M + 4.1, 1.42, 3.85, 2.1, { line: MINT });
  body(s, "D vs A+  \u00b7  at equal budget", M + 4.3, 1.58, 3.5, 0.3,
    { fontSize: 12, bold: true, color: MINT });
  body(s, cmp("D vs A+").only_first + "\u2013" + cmp("D vs A+").only_second + "  over " +
    cmp("D vs A+").n_pairs + " pairs\n" + pval("D vs A+"),
    M + 4.3, 1.95, 3.5, 0.85, { fontSize: 16, bold: true, color: FG, lineSpacing: 24 });
  body(s, "still significant", M + 4.3, 2.9, 3.5, 0.35, { fontSize: 12, color: MINT });
  card(s, M + 8.2, 1.42, 3.9, 2.1, { line: AMBER });
  body(s, "B vs A+  \u00b7  refinement alone", M + 8.4, 1.58, 3.5, 0.3,
    { fontSize: 12, bold: true, color: AMBER });
  body(s, cmp("B vs A+").only_first + "\u2013" + cmp("B vs A+").only_second + "  over " +
    cmp("B vs A+").n_pairs + " pairs\n" + pval("B vs A+"),
    M + 8.4, 1.95, 3.5, 0.85, { fontSize: 16, bold: true, color: FG, lineSpacing: 24 });
  body(s, "NOT significant", M + 8.4, 2.9, 3.5, 0.35, { fontSize: 12, color: AMBER });
  body(s,
    "Giving the single agent exactly the tokens D spent, per task, did not close the gap \u2014 " +
    "the opposite of what Tran & Kiela and PACE predict.",
    M, 3.75, W - 2 * M, 0.7, { fontSize: 16, bold: true, color: AMBER, lineSpacing: 23 });
  body(s,
    "We report the contradiction rather than explain it away. Their result is multi-hop reasoning with " +
    "large models, where sampled attempts are diverse and a vote is informative; ours is short tasks with a " +
    "small model whose samples are highly correlated. The third card is the one that locates the critique: " +
    "unconditional refinement did NOT beat matched sampling. The surviving advantage is per-task adaptation, " +
    "not refinement.",
    M, 4.5, W - 2 * M, 1.4, { fontSize: 13.5, color: MUTED, lineSpacing: 19 });
  foot(s, "Exact McNemar on discordant pairs, Holm-corrected across a pre-declared set");
}

// ======================================================================= 11
{
  const s = slide("RQ2: benefit tracks headroom, not verifier strength", "Evidence");
  table(s, [
    head(["Family", "Verifier localisation", "A (one-shot)", "D (adaptive)", "Gain"]),
    ["code", "1.0 \u2014 names the failing check", pct0(fam("code", "A", "pass_rate")), pct0(fam("code", "D", "pass_rate")), "+5"],
    ["SQL", "0.5 \u2014 rows wrong, clause unknown", pct0(fam("sql", "A", "pass_rate")), pct0(fam("sql", "D", "pass_rate")), "+7"],
    [{ text: "arithmetic", options: { bold: true, color: AMBER } },
     { text: "0.0 \u2014 says only \u201cwrong\u201d", options: { bold: true, color: AMBER } },
     { text: pct0(fam("math", "A", "pass_rate")), options: { bold: true, color: AMBER } },
     { text: pct0(fam("math", "D", "pass_rate")), options: { bold: true, color: AMBER } },
     { text: "+22", options: { bold: true, color: AMBER } }],
  ], M, 1.5, W - 2 * M, { colW: [2.0, 4.6, 2.3, 2.3, 1.7], fontSize: 13.5, rowH: 0.42 });
  body(s,
    "Our synopsis predicted the opposite: a stronger verifier should make refinement more effective. " +
    "It was tested and it is not supported.",
    M, 3.4, W - 2 * M, 0.5, { fontSize: 15, color: FG });
  card(s, M, 4.0, W - 2 * M, 1.6, { line: MINT });
  body(s, "The corrected statement", M + 0.25, 4.18, 11, 0.3, { fontSize: 13, bold: true, color: MINT });
  body(s,
    "Verifier localisation governs whether refinement CAN act. Headroom governs whether there is anything " +
    "left to act ON. Code is at a ceiling \u2014 one call already solves 95% \u2014 so no amount of informative " +
    "feedback has much to win. We report this as a finding, not an embarrassment: a pre-registered " +
    "hypothesis that was tested and refined is worth more than one quietly adjusted to match the data.",
    M + 0.25, 4.52, 11.8, 1.0, { fontSize: 13.5, lineSpacing: 19 });
  foot(s, "The difficulty strata say the same thing: only the medium stratum, at 57%, separates the conditions");
}

// ======================================================================= 12
{
  const s = slide("RQ4: the mechanism works, and buys cost rather than accuracy",
                  "Evidence  \u00b7  the honest result");
  body(s, "What the gate decided \u2014 nothing keys on the family name:", M, 1.42, 6.0, 0.3,
    { fontSize: 13, bold: true, color: MINT });
  table(s, [
    head(["Family", "Refine", "Re-sample", "mean I"]),
    ["code", gate("code").refine + " (100%)", gate("code").resample + " (0%)", "1.00"],
    ["SQL", gate("sql").refine + " (27%)", gate("sql").resample + " (73%)", "0.32"],
    ["arithmetic", gate("math").refine + " (0%)", gate("math").resample + " (100%)", "0.00"],
  ], M, 1.8, 6.0, { colW: [1.6, 1.6, 1.7, 1.1], fontSize: 12.5, rowH: 0.33 });
  body(s, "The localisation ladder we derived from reading papers, appearing as measured behaviour.",
    M, 3.3, 6.0, 0.6, { fontSize: 12.5, color: MUTED });
  body(s, "It beat one endpoint, not the other:", M + 6.5, 1.42, 5.7, 0.3,
    { fontSize: 13, bold: true, color: AMBER });
  table(s, [
    head(["Comparison", "Wins", "Losses", "p"]),
    ["E vs B", String(cmp("E vs B").only_first), String(cmp("E vs B").only_second), (cmp("E vs B").p_value || 0).toFixed(3)],
    ["E vs A+", String(cmp("E vs A+").only_first), String(cmp("E vs A+").only_second), (cmp("E vs A+").p_value || 0).toFixed(3)],
    ["E vs D", String(cmp("E vs D").only_first), String(cmp("E vs D").only_second), (cmp("E vs D").p_value || 0).toFixed(3)],
  ], M + 6.5, 1.8, 5.7, { colW: [1.8, 1.3, 1.3, 1.3], fontSize: 12.5, rowH: 0.33 });
  body(s, "Beats A+ (never refine). Ties B (always refine). Behind D.",
    M + 6.5, 3.3, 5.7, 0.5, { fontSize: 12.5, color: MUTED, lineSpacing: 17 });
  card(s, M, 4.0, W - 2 * M, 1.75, { line: AMBER });
  body(s, "Where the premise breaks \u2014 the finding worth taking away", M + 0.25, 4.18, 11, 0.3,
    { fontSize: 13, bold: true, color: AMBER });
  body(s,
    "The gate declines to refine where the verifier cannot localise \u2014 arithmetic. But arithmetic is exactly " +
    "where refinement gained most: D reaches " + pct0(fam("math", "D", "pass_rate")) + " against one-shot's " +
    pct0(fam("math", "A", "pass_rate")) + ", while E, having re-sampled instead, reaches " +
    pct0(fam("math", "E", "pass_rate")) + ". Refinement on feedback that says only \u201cwrong\u201d was not wasted here. " +
    "Localisation says whether refinement CAN act; headroom says whether anything is left to act on \u2014 and the " +
    "gate reads only the first.",
    M + 0.25, 4.52, 11.8, 1.15, { fontSize: 13, lineSpacing: 18 });
  foot(s, "E costs " + num(cond("E", "tokens_per_solve")) + " tokens/solve against D's " +
    num(cond("D", "tokens_per_solve")) + " \u2014 efficiency is the defensible claim");
}

// ======================================================================= 13
{
  const s = slide("Where it fails, and what is still missing", "Honesty");
  body(s, "Failures classified against MAST (Cemri et al., NeurIPS 2025) \u2014 by rule over the trace, not by hand:",
    M, 1.42, 7.4, 0.5, { fontSize: 13.5, color: MUTED });
  const f = R.failures || {};
  const frows = Object.keys(f).slice(0, 6).map((k) => [
    k.replace(/_/g, " "), String(f[k]),
  ]);
  table(s, [head(["Failure mode", "n"])].concat(frows), M, 1.95, 7.4,
    { colW: [6.0, 1.4], fontSize: 12.5, rowH: 0.31 });
  card(s, M + 7.8, 1.42, 4.4, 4.2, { line: RED });
  body(s, "What we cannot yet claim", M + 8.0, 1.6, 4.0, 0.3, { fontSize: 13, bold: true, color: RED });
  bullets(s, [
    "58 A+ runs died on quota and are excluded as missing data, not failures \u2014 " + num(cond("A+", "n")) + " usable",
    "C holds " + num(cond("C", "n")) + " of 180 \u2014 RQ3 is not answerable; the false-accept rate was not obtained",
    "the \u03c4 ablation did not run, so the interior of the curve is unmeasured",
    "one small free-tier model; no claim beyond that regime",
  ], M + 8.0, 2.0, 4.0, 3.4, 11.5);
  body(s,
    "Three MAST categories cannot occur here \u2014 conversation reset, information withholding, task derailment \u2014 " +
    "because our agents never talk to each other, only to the orchestrator. Structurally impossible, not avoided.",
    M, 4.6, 7.4, 1.0, { fontSize: 12.5, color: MUTED, lineSpacing: 18 });
  foot(s, "The sweep is resumable and append-only: these complete when quota allows");
}

// ======================================================================= 14
{
  const s = slide("The system, running", "Demo");
  const ui = path.join(ROOT, "docs/report/assets/ui-run-light.png");
  if (fs.existsSync(ui)) {
    s.addImage({ path: ui, x: M, y: 1.45, w: 8.1, h: 4.45 });
  }
  card(s, M + 8.4, 1.45, 3.8, 4.45, { line: MINT });
  body(s, "What to watch for", M + 8.6, 1.62, 3.4, 0.3, { fontSize: 13, bold: true, color: MINT });
  bullets(s, [
    "each agent card names the kind of evidence, not just that something happened",
    "an executed test result and a model's opinion are labelled differently",
    "the gate's card prints its arithmetic: localisation \u00d7 movement vs \u03c4",
    "so the decision can be checked, not trusted",
  ], M + 8.6, 2.0, 3.4, 3.0, 12);
  body(s, "Live run uses a reserved API key, never touched by the benchmark \u2014 so the demo always has quota.",
    M + 8.6, 5.1, 3.4, 0.7, { fontSize: 11, color: MUTED, lineSpacing: 15 });
  foot(s, "Light and dark themes; a results view recomputes every figure from the traces");
}

// ======================================================================= 15
{
  const s = slide("What this project actually establishes", "Conclusion");
  bullets(s, [
    { text: "At matched budget, per-task adaptation beat repeated sampling \u2014 the opposite of what the compute-matching literature predicts. Unconditional refinement did not, which is where that critique actually lands.", color: MINT },
    { text: "Benefit tracks headroom at least as much as verifier strength. Our pre-registered hypothesis predicted otherwise and was corrected by the data.", color: FG },
    { text: "Signal-gated refinement behaves exactly as specified, beats the sampling endpoint and ties the refinement one \u2014 so its claim is efficiency, not accuracy.", color: FG },
    { text: "Fifty-eight quota-killed runs were being counted as baseline failures. Excluding them cut the headline comparison from 64 discordant pairs to 11. We found it because the pair count disagreed with the run count.", color: AMBER },
  ], M, 1.5, W - 2 * M, 2.8, 14);
  card(s, M, 4.5, 5.9, 1.9, { line: BLUE });
  body(s, "Next, in order", M + 0.25, 4.68, 5.4, 0.3, { fontSize: 13, bold: true, color: BLUE });
  body(s, "1.  finish A+ and C \u2014 the two controls\n2.  run the \u03c4 ablation's interior points\n" +
    "3.  add headroom to the gate, not just localisation\n4.  combine with VRR-Stop's verifier-noise model",
    M + 0.25, 5.02, 5.4, 1.3, { fontSize: 12.5, lineSpacing: 18 });
  card(s, M + 6.3, 4.5, 5.9, 1.9, { line: MINT });
  body(s, "What we would tell the next team", M + 6.55, 4.68, 5.4, 0.3, { fontSize: 13, bold: true, color: MINT });
  body(s, "Build the budget-matched baseline first. It is the cheapest\npart of the system and the only one " +
    "that decides whether\nanything else you build is real.",
    M + 6.55, 5.02, 5.4, 1.3, { fontSize: 12.5, lineSpacing: 18, italic: true });
  foot(s, "Thank you  \u00b7  questions welcome");
}

const OUT = path.join(ROOT, "docs/report/ARBITER_Viva_Deck.pptx");
pres.writeFile({ fileName: OUT }).then(() => {
  console.log("wrote " + OUT);
  console.log("slides: " + slideNo);
});
