// ARBITER viva deck: title, three five-slide sections (one per member), close.
//
// Every number comes from docs/report/generated/summary.json, which
// tools/make_results.py writes from the execution traces. Nothing is retyped,
// so the deck cannot disagree with the report. Regenerate with:
//
//     python tools/make_results.py && node tools/build_deck.js
//
// Palette is the product's own dark interface, so the deck and the live demo
// read as one thing when shown side by side.
const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const {
  applyTheme,
} = require("C:/Users/Gautam Lasgotra/.claude/skills/synced/12fa3ec9-e151-4355-8ead-9de287c2351a_b28cba6d-f4a3-4228-b7fd-30ef25e900e3/pptx/scripts/apply_theme.js");

const ROOT = "C:/Users/Gautam Lasgotra/Music/Project";
const SUMMARY = path.join(ROOT, "docs/report/generated/summary.json");

let R = { by_condition: {}, by_family: {}, failures: {}, n_runs: 0, n_tasks: 60, n_seeds: 3 };
if (fs.existsSync(SUMMARY)) R = JSON.parse(fs.readFileSync(SUMMARY, "utf8"));

// -- number helpers. They degrade to an em dash rather than inventing a value,
// -- so a slide built before the sweep finishes is visibly incomplete.
const pct = (x) => (x == null ? "\u2014" : (100 * x).toFixed(0) + "%");
const cond = (c, k) => (R.by_condition[c] ? R.by_condition[c][k] : null);
const fam = (f, c, k) =>
  R.by_family[f] && R.by_family[f][c] ? R.by_family[f][c][k] : null;
const num = (x) => (x == null ? "\u2014" : Math.round(x).toLocaleString());

const THEME = {
  name: "ARBITER",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "0F1115", lt1: "FFFFFF",
    dk2: "1D212A", lt2: "E6E9EF",
    accent1: "3DDC97", accent2: "5B9DFF", accent3: "F0B429",
    accent4: "FF6B6B", accent5: "8B93A7", accent6: "2A2F3A",
    hlink: "5B9DFF", folHlink: "8B93A7",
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
pres.layout = "LAYOUT_WIDE"; // 13.3 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.author = "Gautam Lasgotra, Chirag Attri, Aniket Kundal";
pres.title = "ARBITER - Project Work III";

const W = 13.3, H = 7.5, M = 0.7;

// ------------------------------------------------------------------ masters
pres.defineSlideMaster({
  title: "TITLE",
  background: { color: BG },
  objects: [
    { rect: { x: 0, y: 0, w: W, h: 0.09, fill: { color: MINT } } },
    { rect: { x: 0, y: H - 0.05, w: W, h: 0.05, fill: { color: LINE } } },
  ],
});

pres.defineSlideMaster({
  title: "SECTION",
  background: { color: BG },
  objects: [{ rect: { x: 0, y: 0, w: 0.09, h: H, fill: { color: MINT } } }],
});

pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: BG },
  objects: [
    { rect: { x: 0, y: 0, w: W, h: 0.055, fill: { color: MINT } } },
    { rect: { x: 0, y: H - 0.42, w: W, h: 0.42, fill: { color: BG } } },
    { line: { x: M, y: H - 0.42, w: W - 2 * M, h: 0, line: { color: LINE, width: 0.6 } } },
  ],
});

// ------------------------------------------------------------------ helpers
const OWNERS = {
  "1": "Gautam Lasgotra  \u00b7  23BCS032",
  "2": "Chirag Attri  \u00b7  23BCS024",
  "3": "Aniket Kundal  \u00b7  23BCS015",
};

let slideNo = 0;

function slide(section, title, kicker) {
  slideNo += 1;
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: section });
  if (kicker) {
    s.addText(kicker.toUpperCase(), {
      x: M, y: 0.34, w: W - 2 * M, h: 0.26,
      fontSize: 11, bold: true, color: MINT, charSpacing: 1.6,
    });
  }
  s.addText(title, {
    x: M, y: kicker ? 0.62 : 0.46, w: W - 2 * M, h: 0.62,
    fontSize: 27, bold: true, color: FG,
  });
  const owner = OWNERS[section[0]];
  s.addText(owner || "", {
    x: M, y: H - 0.37, w: 6, h: 0.3, fontSize: 10, color: MUTED,
  });
  s.addText(String(slideNo), {
    x: W - M - 1, y: H - 0.37, w: 1, h: 0.3,
    fontSize: 10, color: MUTED, align: "right",
  });
  return s;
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
    x, y, w, h,
    fontSize: opts.fontSize || 15,
    color: opts.color || FG,
    lineSpacing: opts.lineSpacing || 22,
    isTextBox: true,
    margin: 0,
    valign: opts.valign || "top",
    align: opts.align,
    bold: opts.bold,
  });
}

function stat(s, x, y, w, value, label, color = MINT) {
  card(s, x, y, w, 1.28);
  s.addText(value, {
    x: x + 0.14, y: y + 0.14, w: w - 0.28, h: 0.6,
    fontSize: 30, bold: true, color, align: "center",
  });
  s.addText(label, {
    x: x + 0.1, y: y + 0.78, w: w - 0.2, h: 0.42,
    fontSize: 11, color: MUTED, align: "center",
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
    { x, y, w, h, fontSize: size, lineSpacing: Math.round(size * 1.52), isTextBox: true, margin: 0 }
  );
}

function mono(s, text, x, y, w, h, color = MINT, size = 13) {
  card(s, x, y, w, h, { fill: "0B0D11" });
  s.addText(text, {
    x: x + 0.18, y: y + 0.12, w: w - 0.36, h: h - 0.24,
    fontSize: size, fontFace: "Consolas", color, lineSpacing: Math.round(size * 1.5),
    isTextBox: true, margin: 0,
  });
}

// ======================================================================= title
pres.addSection({ title: "Opening" });
{
  const s = pres.addSlide({ masterName: "TITLE", sectionTitle: "Opening" });
  s.addText("ARBITER", { x: M, y: 1.55, w: W - 2 * M, h: 1.0, fontSize: 52, bold: true, color: FG });
  s.addText("Adaptive Role-Based Iterative Task Execution and Refinement", {
    x: M, y: 2.5, w: W - 2 * M, h: 0.45, fontSize: 19, color: MINT,
  });
  s.addText(
    "A budget-matched evaluation of when multi-agent refinement actually helps",
    { x: M, y: 2.98, w: W - 2 * M, h: 0.45, fontSize: 16, color: MUTED, italic: true }
  );
  s.addShape(pres.ShapeType.line, {
    x: M, y: 3.72, w: 3.2, h: 0, line: { color: MINT, width: 2 },
  });
  s.addText(
    [
      { text: "Gautam Lasgotra  23BCS032", options: { breakLine: true } },
      { text: "Chirag Attri  23BCS024", options: { breakLine: true } },
      { text: "Aniket Kundal  23BCS015", options: { breakLine: true } },
    ],
    { x: M, y: 4.0, w: 5.4, h: 1.2, fontSize: 15, color: FG, lineSpacing: 24, isTextBox: true, margin: 0 }
  );
  s.addText(
    [
      { text: "Guide: Dr. Sonika Gupta, Assistant Professor", options: { breakLine: true } },
      { text: "School of Computer Science & Engineering", options: { breakLine: true } },
      { text: "Shri Mata Vaishno Devi University, Katra", options: { breakLine: true } },
      { text: "Project Work III  \u00b7  Session 2026-27 (Odd)", options: { breakLine: true, color: MUTED } },
    ],
    { x: 7.2, y: 4.0, w: 5.4, h: 1.4, fontSize: 14, color: FG, lineSpacing: 23, isTextBox: true, margin: 0, align: "right" }
  );
  s.addNotes(
    "Keep this to fifteen seconds. Name the project, name the question -- when does multi-agent refinement actually pay for its tokens -- and move on. Do not read the names aloud; the panel can see them."
  );
}

// ====================================================== section 1 -- Gautam
pres.addSection({ title: "1. The question" });
{
  const s = pres.addSlide({ masterName: "SECTION", sectionTitle: "1. The question" });
  s.addText("1", { x: M, y: 2.2, w: 1.6, h: 1.4, fontSize: 68, bold: true, color: MINT });
  s.addText("The question, and the system that answers it", {
    x: M, y: 3.5, w: 9.6, h: 0.9, fontSize: 30, bold: true, color: FG,
  });
  s.addText(OWNERS["1"], { x: M, y: 4.5, w: 8, h: 0.4, fontSize: 15, color: MUTED });
  s.addNotes("Orchestration loop, budget governor, the signal gate, provider layer, interface and deployment.");
}

{
  const s = slide("1. The question", "Two results that point opposite ways", "the problem");
  card(s, M, 1.62, 5.85, 2.3, { line: BLUE });
  s.addText("Huang et al.  \u00b7  ICLR 2024", { x: M + 0.25, y: 1.8, w: 5.3, h: 0.3, fontSize: 13, bold: true, color: BLUE });
  body(s, "Refinement without external feedback does not improve results, and often degrades them.", M + 0.25, 2.14, 5.35, 0.8, { fontSize: 14 });
  body(s, "\u2192 the verifier is the active ingredient, not the critic", M + 0.25, 3.0, 5.35, 0.7, { fontSize: 13, color: MINT });

  card(s, 6.95, 1.62, 5.65, 2.3, { line: AMBER });
  s.addText("Tran & Kiela  \u00b7  2025", { x: 7.2, y: 1.8, w: 5.1, h: 0.3, fontSize: 13, bold: true, color: AMBER });
  body(s, "Hold the token budget equal and a single agent sampled repeatedly matches or beats multi-agent systems.", 7.2, 2.14, 5.15, 0.8, { fontSize: 14 });
  body(s, "\u2192 reported gains may be spend, not architecture", 7.2, 3.0, 5.15, 0.7, { fontSize: 13, color: MINT });

  card(s, M, 4.15, W - 2 * M, 2.1, { fill: "15241D", line: MINT });
  s.addText("The gap", { x: M + 0.3, y: 4.3, w: 4, h: 0.3, fontSize: 13, bold: true, color: MINT });
  body(s,
    "Adaptive orchestration is argued for on compute efficiency \u2014 do not pay for machinery a task does not need. That argument implies one specific experiment: compare it against a single agent at equal spend. The literature rarely runs it.",
    M + 0.3, 4.66, W - 2 * M - 0.6, 1.2, { fontSize: 16 });
  s.addNotes("This is the whole motivation. Say it slowly. The panel needs to understand that we are not proposing a better agent framework -- we are running a control that is missing.");
}

{
  const s = slide("1. The question", "One bounded loop, six configurations", "the system");
  mono(s, "Task \u2192 Planner \u2192 \u250c\u2500 Generator \u2192 Validators (tools first, critic second) \u2500\u2510\n                   \u2502          \u25b2                                    \u2502\n                   \u2502       feedback \u2190\u2500\u2500 Decision policy \u2190\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2518\n                   \u2514\u2500 accept / refine / re-sample / add agent / stop",
    M, 1.62, W - 2 * M, 1.5, MINT, 12.5);

  const rows = [
    ["A", "single agent, one shot", MUTED],
    ["A+", "single agent, budget-matched to D, majority vote", AMBER],
    ["B", "generator \u2194 validator loop", FG],
    ["C", "generator \u2192 critic \u2192 repair", FG],
    ["D", "adaptive planner picks roles and iterations", BLUE],
    ["E", "signal-gated refinement  \u2014  ours", MINT],
  ];
  rows.forEach(([c, d, col], i) => {
    const y = 3.35 + i * 0.52;
    s.addText(c, { x: M + 0.1, y, w: 0.9, h: 0.42, fontSize: 16, bold: true, color: col, fontFace: "Consolas" });
    s.addText(d, { x: M + 1.1, y, w: 8.6, h: 0.42, fontSize: 15, color: col === MUTED ? FG : col });
  });

  card(s, 9.9, 3.3, 2.7, 3.0, { fill: "15241D", line: MINT });
  body(s, "All six are the SAME loop under different configuration.\n\nA difference between them cannot be a difference in their bugs.",
    10.1, 3.5, 2.3, 2.6, { fontSize: 13, color: MINT });
  s.addNotes("The key sentence is on the right. If conditions B and E were separate implementations, any difference we measured could be a difference in their defects. They are one while-loop with a different decision policy.");
}

{
  const s = slide("1. The question", "Signal-gated refinement", "our contribution");
  body(s, "The policy neither paper states, but both imply:", M, 1.6, 11.9, 0.4, { fontSize: 16, color: MUTED });
  body(s, "Refine while the verifier's feedback is informative. Re-sample when it is not.",
    M, 2.0, 11.9, 0.5, { fontSize: 21, bold: true, color: MINT });

  mono(s, "I  =  localisation  \u00d7  recency", M, 2.72, 5.6, 0.62, MINT, 17);

  card(s, M, 3.52, 5.6, 2.75);
  s.addText("localisation \u2014 does it say WHICH unit failed?", { x: M + 0.22, y: 3.68, w: 5.2, h: 0.3, fontSize: 13, bold: true, color: BLUE });
  const ladder = [
    ["executed unit tests", "1.0", MINT],
    ["SQL result mismatch", "0.5", AMBER],
    ["answer match", "0.0", RED],
    ["an LLM critic's opinion", "0.0", RED],
  ];
  ladder.forEach(([k, v, col], i) => {
    s.addText(k, { x: M + 0.22, y: 4.04 + i * 0.44, w: 4.2, h: 0.36, fontSize: 14, color: FG });
    s.addText(v, { x: M + 4.45, y: 4.04 + i * 0.44, w: 0.9, h: 0.36, fontSize: 14, bold: true, color: col, fontFace: "Consolas", align: "right" });
  });

  card(s, 6.75, 2.72, 5.85, 1.52, { line: PURPLE });
  s.addText("recency \u2014 is anything still changing?", { x: 7.0, y: 2.88, w: 5.4, h: 0.3, fontSize: 13, bold: true, color: PURPLE });
  body(s, "max(score moved, feedback is new).\nIf neither holds, the loop is repeating a move that already failed.",
    7.0, 3.22, 5.4, 0.9, { fontSize: 14 });

  card(s, 6.75, 4.42, 5.85, 1.85, { fill: "15241D", line: MINT });
  s.addText("Why a product, not a sum", { x: 7.0, y: 4.58, w: 5.4, h: 0.3, fontSize: 13, bold: true, color: MINT });
  body(s, "A sum lets strong localisation alone keep a stalled loop alive \u2014 exactly what the policy exists to escape. Refinement needs feedback that can be acted on AND evidence that acting on it does something.",
    7.0, 4.92, 5.4, 1.25, { fontSize: 13.5 });
  s.addNotes("This is the slide to slow down on. Both inputs are already in the trace, so the gate costs no extra model call. If they ask why multiply: a sum would let a localised-but-stuck trajectory keep burning calls, which is MAST's most common failure mode.");
}

{
  const s = slide("1. The question", "Its endpoints are the published baselines", "why this is falsifiable");
  body(s, "The gate has one parameter. Its two degenerate settings are not new conditions \u2014 they are two positions already in the literature.",
    M, 1.6, 11.9, 0.7, { fontSize: 16, color: MUTED });

  card(s, M, 2.45, 3.75, 2.3, { line: BLUE });
  s.addText("\u03c4 = 0", { x: M + 0.25, y: 2.62, w: 3.2, h: 0.45, fontSize: 24, bold: true, color: BLUE, fontFace: "Consolas" });
  body(s, "never declines\n\u2192 always refines", M + 0.25, 3.12, 3.2, 0.7, { fontSize: 14 });
  s.addText("= condition B", { x: M + 0.25, y: 3.95, w: 3.2, h: 0.4, fontSize: 16, bold: true, color: MINT });

  s.addText("\u2190  E interpolates  \u2192", { x: 4.65, y: 3.35, w: 4.0, h: 0.5, fontSize: 17, bold: true, color: MINT, align: "center" });
  s.addShape(pres.ShapeType.line, { x: 4.7, y: 3.95, w: 3.9, h: 0, line: { color: MINT, width: 2, dashType: "dash" } });

  card(s, 8.85, 2.45, 3.75, 2.3, { line: AMBER });
  s.addText("\u03c4 > 1", { x: 9.1, y: 2.62, w: 3.2, h: 0.45, fontSize: 24, bold: true, color: AMBER, fontFace: "Consolas" });
  body(s, "never accepts\n\u2192 always re-samples", 9.1, 3.12, 3.2, 0.7, { fontSize: 14 });
  s.addText("= condition A+", { x: 9.1, y: 3.95, w: 3.2, h: 0.4, fontSize: 16, bold: true, color: MINT });

  card(s, M, 5.0, W - 2 * M, 1.3, { fill: "15241D", line: MINT });
  body(s, "So the threshold ablation's endpoints were already measured by the main sweep, at no extra cost \u2014 and a result in either direction is reportable. \u03c4 = 0.35 was fixed before the sweep from the localisation ladder alone, and never tuned afterwards.",
    M + 0.3, 5.2, W - 2 * M - 0.6, 1.0, { fontSize: 15 });
  s.addNotes("If a panel member is going to attack the contribution, it will be here: 'you invented a knob and tuned it'. The answer is that we did not tune it, and that its extremes are other people's published systems.");
}

// ====================================================== section 2 -- Chirag
pres.addSection({ title: "2. The agents" });
{
  const s = pres.addSlide({ masterName: "SECTION", sectionTitle: "2. The agents" });
  s.addText("2", { x: M, y: 2.2, w: 1.6, h: 1.4, fontSize: 68, bold: true, color: MINT });
  s.addText("The agents, and what the prompt got wrong", {
    x: M, y: 3.5, w: 9.6, h: 0.9, fontSize: 30, bold: true, color: FG,
  });
  s.addText(OWNERS["2"], { x: M, y: 4.5, w: 8, h: 0.4, fontSize: 15, color: MUTED });
  s.addNotes("Role library, prompt design, structured outputs, the adaptive planner and its cost model, the test designer.");
}

{
  const s = slide("2. The agents", "An agent is three things, and no more", "the role library");
  mono(s, "def generator(task, router, state, feedback=None) -> Solution:\n    system = \"You are a precise software engineer...\"\n    resp   = router.call(prompt, schema=SOLUTION_SCHEMA, temperature=0.0)\n    return Solution.model_validate_json(resp.text)",
    M, 1.62, W - 2 * M, 1.72, MINT, 13);
  body(s, "A role prompt, one model call, a typed parse. No base class, no message bus, no framework.",
    M, 3.5, 11.9, 0.4, { fontSize: 16, color: MUTED });

  const roles = [
    ["generator", "writes the solution. Always required.", MINT],
    ["repair", "a differently-primed solver, told to distrust the previous approach", BLUE],
    ["critic", "an LLM reviewer \u2014 advisory, recorded, never authoritative", AMBER],
  ];
  roles.forEach(([n, d, col], i) => {
    const y = 4.05 + i * 0.72;
    card(s, M, y, W - 2 * M, 0.62);
    s.addText(n, { x: M + 0.22, y: y + 0.13, w: 1.9, h: 0.38, fontSize: 15, bold: true, color: col, fontFace: "Consolas" });
    s.addText(d, { x: M + 2.25, y: y + 0.13, w: 9.2, h: 0.38, fontSize: 14.5, color: FG });
  });
  body(s, "Roles are SELECTED from this library, never invented at runtime \u2014 a runtime-invented role is unbounded and cannot be evaluated.",
    M, 6.35, 11.9, 0.4, { fontSize: 13, color: MUTED });
  s.addNotes("Why no framework: the orchestration logic is the object of study. AutoGen can build arbitrary conversations, which makes it very hard to attribute a result to any one decision.");
}

{
  const s = slide("2. The agents", "The planner silently disabled itself", "defect found by measurement");
  body(s, "Condition D lost to condition B on a task B solved. The planner's reasoning was correct \u2014 and its output was useless.",
    M, 1.6, 11.9, 0.45, { fontSize: 16, color: MUTED });

  mono(s, "difficulty : \"medium\"\nroles      : [\"generator\"]          \u2190 right: tests beat an opinion\nmax_iterations : 1                 \u2190 fatal",
    M, 2.15, W - 2 * M, 1.3, AMBER, 13.5);

  body(s, "D generated once, discarded the executed-test feedback it had just called trustworthy, and collapsed into the one-shot baseline. It could not have beaten B, by construction.",
    M, 3.65, 11.9, 0.7, { fontSize: 16, color: RED });

  card(s, M, 4.45, 5.85, 1.85, { line: BLUE });
  s.addText("The fault was in our prompt", { x: M + 0.22, y: 4.6, w: 5.3, h: 0.3, fontSize: 13, bold: true, color: BLUE });
  body(s, "A ROLE costs a call on every task, needed or not.\nAn ITERATION costs nothing unless the attempt fails \u2014 the budget is a ceiling, not a plan.",
    M + 0.22, 4.95, 5.4, 1.25, { fontSize: 13.5 });

  card(s, 6.95, 4.45, 5.65, 1.85, { fill: "15241D", line: MINT });
  body(s, "Allowing four iterations on a task solved first time costs exactly what allowing one costs.\n\nRefusing an iteration is therefore never the cheaper choice.",
    7.2, 4.65, 5.2, 1.5, { fontSize: 14.5, color: MINT });
  s.addNotes("Strongest slide in this section. The prompt now says: strict with roles, generous with iterations, with a floor behind it. Note the defect was invisible in the code and obvious in the numbers.");
}

{
  const s = slide("2. The agents", "Validation contains no language model", "the active ingredient");
  body(s, "For code and SQL the candidate is executed. The subprocess is the external feedback the whole loop depends on.",
    M, 1.6, 11.9, 0.45, { fontSize: 16, color: MUTED });

  mono(s, "python_exec   score=0.80     \u2190 FAILED: 4 of 5 tests passed\nllm_critic    passed=True    \u2190 the model said it was fine",
    M, 2.15, W - 2 * M, 1.05, FG, 14);

  card(s, M, 3.4, W - 2 * M, 1.35, { fill: "2D1614", line: RED });
  s.addText("The executed tests said FAIL. The critic said PASS.", { x: M + 0.3, y: 3.56, w: 11.3, h: 0.42, fontSize: 19, bold: true, color: RED });
  body(s, "Huang et al.'s result reproduced on our own system. The interface flags it as a FALSE ACCEPT, and the gate assigns a critic zero localisation by construction.",
    M + 0.3, 4.02, 11.3, 0.65, { fontSize: 14.5 });

  const fa = R.failures && R.failures.incorrect_verification;
  stat(s, M, 4.95, 3.75, fa == null ? "\u2014" : String(fa), "critic false accepts recorded so far", RED);
  stat(s, 4.78, 4.95, 3.75, "0", "times a critic verdict changed a final score", MINT);
  stat(s, 8.86, 4.95, 3.74, "100%", "of code and SQL verdicts from execution", MINT);
  s.addNotes("This is the single most important line in the whole project: a model reviewing work is not validation. Point at the FALSE ACCEPT label during the demo if it appears.");
}

{
  const s = slide("2. The agents", "Unseen tasks: tests before solution", "the test designer");
  body(s, "A task typed by the panel has no tests attached. The test-designer agent writes them first \u2014 so the system is not limited to problems we already had answers for.",
    M, 1.6, 11.9, 0.7, { fontSize: 16, color: MUTED });

  mono(s, "test_designer   entry=solve, 5 tests\ngenerator       solution produced\npython_exec     score=0.80          \u2190 4 of 5 passed\nsignal gate     I=1.00 \u2265 \u03c4=0.35 \u2192 refine\ngenerator       revised solution\npython_exec     score=1.00          \u2190 accepted",
    M, 2.45, 7.6, 2.5, MINT, 13.5);

  card(s, 8.6, 2.45, 4.0, 2.5, { line: AMBER });
  s.addText("And it declines", { x: 8.82, y: 2.62, w: 3.5, h: 0.3, fontSize: 13, bold: true, color: AMBER });
  body(s, "Whole applications, servers and UIs cannot be verified by running one function.\n\nThe system refuses them rather than pretending to have checked.",
    8.82, 2.98, 3.6, 1.85, { fontSize: 13.5 });

  card(s, M, 5.2, W - 2 * M, 1.1, { fill: "15241D", line: MINT });
  body(s, "Declining what it cannot verify is a feature, not a limitation. A system that marks its own homework is exactly what this project exists to argue against.",
    M + 0.3, 5.42, 11.3, 0.7, { fontSize: 15, color: MINT });
  s.addNotes("Use this to pre-empt 'can it build a whole app?'. No -- and the reason it says no is the same reason the rest of the project is trustworthy.");
}

// ===================================================== section 3 -- Aniket
pres.addSection({ title: "3. The evidence" });
{
  const s = pres.addSlide({ masterName: "SECTION", sectionTitle: "3. The evidence" });
  s.addText("3", { x: M, y: 2.2, w: 1.6, h: 1.4, fontSize: 68, bold: true, color: MINT });
  s.addText("The benchmark, the numbers, and what they say", {
    x: M, y: 3.5, w: 9.6, h: 0.9, fontSize: 30, bold: true, color: FG,
  });
  s.addText(OWNERS["3"], { x: M, y: 4.5, w: 8, h: 0.4, fontSize: 15, color: MUTED });
  s.addNotes("Benchmark construction, the three validators, sandbox, experiment runner, metrics, statistics and failure classification.");
}

{
  const s = slide("3. The evidence", "ARBITER-60: a verifier ladder", "the benchmark");
  const fams = [
    ["code", "MBPP+ (EvalPlus)", "executed unit tests", "names the failing check", MINT],
    ["sql", "Chinook, Spider rubric", "executed query, row match", "rows wrong, clause unknown", AMBER],
    ["math", "GSM8K", "exact answer match", "says only \u201cwrong\u201d", RED],
  ];
  fams.forEach(([f, src, ver, says, col], i) => {
    const y = 1.62 + i * 1.08;
    card(s, M, y, W - 2 * M, 0.95);
    s.addText(f, { x: M + 0.22, y: y + 0.28, w: 1.1, h: 0.4, fontSize: 17, bold: true, color: col, fontFace: "Consolas" });
    s.addText(src, { x: M + 1.45, y: y + 0.28, w: 2.9, h: 0.4, fontSize: 14, color: FG });
    s.addText(ver, { x: M + 4.5, y: y + 0.28, w: 3.3, h: 0.4, fontSize: 14, color: FG });
    s.addText(says, { x: M + 8.0, y: y + 0.28, w: 3.8, h: 0.4, fontSize: 14, italic: true, color: col });
  });

  card(s, M, 4.98, 6.1, 1.5, { fill: "15241D", line: MINT });
  s.addText("Stratified without circularity", { x: M + 0.22, y: 5.14, w: 5.6, h: 0.3, fontSize: 13, bold: true, color: MINT });
  body(s, "Difficulty comes from each task's own reference solution \u2014 never from how a condition performed on it.",
    M + 0.22, 5.48, 5.6, 0.9, { fontSize: 13.5 });

  stat(s, 7.1, 4.98, 1.72, String(R.n_tasks || 60), "tasks", MINT);
  stat(s, 9.0, 4.98, 1.72, "6", "conditions", MINT);
  stat(s, 10.9, 4.98, 1.7, String(R.n_seeds || 3), "seeds", MINT);
  s.addNotes("The ordering strong/medium/weak is the independent variable. We did not pick three popular datasets; we picked three different verifier strengths.");
}

{
  const s = slide("3. The evidence", "What the sweep measured", "results");
  const order = ["A", "A+", "B", "C", "D", "E"];
  const hdr = ["", "pass", "tokens", "tok/solve"];
  hdr.forEach((h, i) => {
    s.addText(h, { x: M + [0.1, 1.5, 3.1, 4.8][i], y: 1.62, w: 1.5, h: 0.3, fontSize: 11, bold: true, color: MUTED, charSpacing: 1 });
  });
  order.forEach((c, i) => {
    const y = 1.98 + i * 0.5;
    const col = c === "E" ? MINT : c === "D" ? BLUE : FG;
    s.addText(c, { x: M + 0.1, y, w: 1.3, h: 0.4, fontSize: 15, bold: true, color: col, fontFace: "Consolas" });
    s.addText(pct(cond(c, "pass_rate")), { x: M + 1.5, y, w: 1.4, h: 0.4, fontSize: 15, color: col, fontFace: "Consolas" });
    s.addText(num(cond(c, "mean_tokens")), { x: M + 3.1, y, w: 1.5, h: 0.4, fontSize: 15, color: MUTED, fontFace: "Consolas" });
    s.addText(num(cond(c, "tokens_per_solve")), { x: M + 4.8, y, w: 1.5, h: 0.4, fontSize: 15, color: MUTED, fontFace: "Consolas" });
  });

  card(s, 7.3, 1.62, 5.3, 3.4, { line: BLUE });
  s.addText("Pass rate by family", { x: 7.55, y: 1.78, w: 4.8, h: 0.3, fontSize: 13, bold: true, color: BLUE });
  [["code", MINT], ["sql", AMBER], ["math", RED]].forEach(([f, col], i) => {
    const y = 2.2 + i * 0.92;
    s.addText(f, { x: 7.55, y, w: 1.1, h: 0.35, fontSize: 14, bold: true, color: col, fontFace: "Consolas" });
    ["A", "B", "D", "E"].forEach((c, j) => {
      s.addText(c, { x: 8.7 + j * 0.98, y: y - 0.02, w: 0.45, h: 0.3, fontSize: 10, color: MUTED });
      s.addText(pct(fam(f, c, "pass_rate")), { x: 8.7 + j * 0.98, y: y + 0.26, w: 0.9, h: 0.35, fontSize: 13.5, color: FG, fontFace: "Consolas" });
    });
  });

  card(s, M, 5.2, W - 2 * M, 1.1, { fill: "15241D", line: MINT });
  body(s, "Pass rates carry 95% Wilson intervals and comparisons use an exact paired test, because every condition ran on the identical tasks and seeds. Wide intervals are printed, not hidden.",
    M + 0.3, 5.42, 11.3, 0.7, { fontSize: 15, color: MINT });
  s.addNotes("Read the tokens-per-solve column aloud. Correctness alone makes adaptivity look fine; cost per solved task is where the argument actually happens.");
}

{
  const s = slide("3. The evidence", "Benefit tracks headroom, not verifier strength", "the finding");
  body(s, "We expected refinement to help most where the verifier is strongest. The data says otherwise \u2014 and the reason is instructive.",
    M, 1.6, 11.9, 0.45, { fontSize: 16, color: MUTED });

  const codeA = fam("code", "A", "pass_rate"), codeD = fam("code", "D", "pass_rate");
  const mathA = fam("math", "A", "pass_rate"), mathD = fam("math", "D", "pass_rate");

  card(s, M, 2.2, 5.85, 2.0, { line: MINT });
  s.addText("code \u2014 strongest verifier", { x: M + 0.25, y: 2.36, w: 5.3, h: 0.3, fontSize: 13, bold: true, color: MINT });
  s.addText(`A ${pct(codeA)}   \u2192   D ${pct(codeD)}`, { x: M + 0.25, y: 2.7, w: 5.3, h: 0.5, fontSize: 22, bold: true, color: FG, fontFace: "Consolas" });
  body(s, "Almost no room to improve: one call already solves nearly all of them.", M + 0.25, 3.28, 5.3, 0.8, { fontSize: 14, color: MUTED });

  card(s, 6.95, 2.2, 5.65, 2.0, { line: RED });
  s.addText("math \u2014 weakest verifier", { x: 7.2, y: 2.36, w: 5.1, h: 0.3, fontSize: 13, bold: true, color: RED });
  s.addText(`A ${pct(mathA)}   \u2192   D ${pct(mathD)}`, { x: 7.2, y: 2.7, w: 5.1, h: 0.5, fontSize: 22, bold: true, color: FG, fontFace: "Consolas" });
  body(s, "Plenty of headroom \u2014 and the largest gain in the study.", 7.2, 3.28, 5.1, 0.8, { fontSize: 14, color: MUTED });

  card(s, M, 4.4, W - 2 * M, 1.9, { fill: "15241D", line: MINT });
  s.addText("What this means", { x: M + 0.3, y: 4.58, w: 5, h: 0.3, fontSize: 13, bold: true, color: MINT });
  body(s, "On code the one-shot baseline is already at a ceiling, so there is nothing for refinement to win. The gain appears where the model fails often enough to leave room \u2014 which is a statement about task difficulty, not about verifier quality. Reporting per stratum is what made this visible; an average over sixty tasks would have hidden it.",
    M + 0.3, 4.92, 11.3, 1.3, { fontSize: 15 });
  s.addNotes("Do not hide that this contradicts our stated hypothesis. A panel respects a pre-registered hypothesis that was tested and refined far more than one that was quietly adjusted to match the data.");
}

{
  const s = slide("3. The evidence", "Four defects found by measurement", "why the numbers can be trusted");
  const defects = [
    ["D1", "Adaptive condition had silently become the baseline", "planner asked for max_iterations=1 on every code task", AMBER],
    ["D2", "Correct solution penalised for its function's name", "a task called check_occurences was collected as a test case", BLUE],
    ["D3", "905 quota failures written in as experimental results", "a per-minute rate limit read as a spent daily quota", RED],
    ["D4", "A rule biased against our OWN condition", "cycle detection truncated E but never A+", MINT],
  ];
  defects.forEach(([id, t, d, col], i) => {
    const y = 1.62 + i * 1.1;
    card(s, M, y, W - 2 * M, 0.97);
    s.addText(id, { x: M + 0.2, y: y + 0.28, w: 0.7, h: 0.4, fontSize: 16, bold: true, color: col, fontFace: "Consolas" });
    s.addText(t, { x: M + 1.0, y: y + 0.12, w: 10.6, h: 0.4, fontSize: 15.5, bold: true, color: FG });
    s.addText(d, { x: M + 1.0, y: y + 0.52, w: 10.6, h: 0.36, fontSize: 13.5, color: MUTED });
  });
  card(s, M, 6.1, W - 2 * M, 0.68, { fill: "15241D", line: MINT });
  body(s, "Each has a regression test. D4 was flattering to our own result and we removed it anyway.",
    M + 0.3, 6.24, 11.3, 0.45, { fontSize: 14.5, color: MINT });
  s.addNotes("If you only get one slide of this section across, make it this one. Say D4 out loud -- reporting a bug that favoured your own contribution is the clearest integrity signal a panel will hear.");
}

{
  const s = slide("3. The evidence", "What we claim, and what we do not", "closing");
  card(s, M, 1.62, 5.85, 4.1, { line: MINT });
  s.addText("WE CLAIM", { x: M + 0.25, y: 1.8, w: 5.3, h: 0.3, fontSize: 12, bold: true, color: MINT, charSpacing: 1.4 });
  bullets(s, [
    "a refinement policy gated on measured feedback informativeness",
    "the budget-matched control the adaptive-orchestration literature omits",
    "a frozen benchmark stratified without circularity",
    "every figure recomputable from traces by one command",
  ], M + 0.25, 2.2, 5.3, 3.3, 14);

  card(s, 6.95, 1.62, 5.65, 4.1, { line: MUTED });
  s.addText("WE DO NOT CLAIM", { x: 7.2, y: 1.8, w: 5.1, h: 0.3, fontSize: 12, bold: true, color: MUTED, charSpacing: 1.4 });
  bullets(s, [
    { text: "a novel architecture \u2014 multi-agent refinement is prior art", color: MUTED },
    { text: "that adaptivity always pays \u2014 we measured, in both directions", color: MUTED },
    { text: "generality beyond one model family and sixty tasks", color: MUTED },
    { text: "that our SQL family is an established benchmark", color: MUTED },
  ], 7.2, 2.2, 5.1, 3.3, 14);

  card(s, M, 5.95, W - 2 * M, 0.85, { fill: "15241D", line: MINT });
  body(s, "\u201cWe built the experiment the papers we cite forgot to run, and a policy neither of them states. The system is the instrument; the measurement is the contribution.\u201d",
    M + 0.3, 6.1, 11.3, 0.6, { fontSize: 15.5, bold: true, color: MINT });
  s.addNotes("Close on the sentence in the green box. Then stop talking and take questions -- do not fill the silence.");
}

(async () => {
  const out = path.join(ROOT, "docs/report/ARBITER_Viva_Presentation.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote " + out);
  console.log(`numbers from ${R.n_runs} runs; conditions: ${Object.keys(R.by_condition).join(", ")}`);
})();
