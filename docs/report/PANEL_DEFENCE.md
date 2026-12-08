# ARBITER — answering the panel

The mid-semester panel asked four things, in different words:

> *Project pehle se tha — isme tumne kya kiya? What is your contribution? Why
> should we prefer your project? Yeh to GPT kar lega.*

They were right to ask, and at mid-sem the honest answer was thin: a working
demo with a results table in which every condition passed 100% of five tasks.
A table like that proves nothing, and a panel can tell.

This document is what to say now. Every number in it is in `traces/arbiter60.jsonl`
and recomputable with one command, so nothing here has to be remembered — it
can be shown.

---

## 1. The one-sentence answer

> **"We built the experiment the papers we cite forgot to run, and a refinement
> policy neither of them states. The system is the instrument; the measurement
> is the contribution."**

If they want it even shorter: *we measured whether multi-agent refinement is
worth its tokens, and built a gate that decides that per iteration.*

---

## 2. "Yeh to GPT kar lega" — the direct answer

Say this plainly, without defensiveness:

> "A language model can write this orchestration loop. It cannot run the
> experiment. What we are submitting is 1,080 task-runs on a frozen,
> digest-identified benchmark, with paired significance tests and four defects
> we found by measurement — including one where our own adaptive condition had
> silently collapsed into the baseline. None of that comes out of a prompt."

Then offer the specific thing they can check:

> "Pick any number in Chapter 6. I will recompute it from the trace file in
> front of you: `python -m arbiter.bench.stats traces/arbiter60.jsonl`."

**Why this lands:** it moves the conversation from *could a model write this
code* (yes) to *did you produce knowledge* (also yes, and it is checkable).

---

## 3. "What is your contribution?" — the four claims

Give them in this order. The first is the one to lead with.

### C1. Signal-Gated Refinement — a mechanism that is ours

The two papers we cite point in opposite directions:

- **Huang et al. (ICLR 2024):** refinement *without external feedback* does not
  help and often hurts. → the verifier is the active ingredient, not the critic.
- **Tran & Kiela (2025):** at *equal token budget*, a single agent sampled
  repeatedly matches or beats multi-agent systems.

Neither states the policy they jointly imply:

> **Refine while the verifier's feedback is actually informative. Re-sample
> when it is not.**

We define informativeness from two things already in the trace:

```
I = localisation × recency
    localisation — does the verdict say WHICH unit failed?
                   executed tests 1.0 | SQL mismatch 0.5 | answer match 0.0
    recency      — is anything still changing?
                   max(score moved, feedback is new)
```

Refine if `I ≥ τ`, otherwise draw an independent sample.

**The line that wins the argument:** the threshold's two degenerate settings
*are* two published baselines.

- `τ = 0` → always refine → **this is condition B** (Self-Refine-style)
- `τ > 1` → never refine → **this is condition A+** (Tran & Kiela's single agent)

So condition E interpolates between two positions already in the literature,
per iteration and per task. The ablation's endpoints came free with the main
sweep. That is why this is a falsifiable mechanism and not a slogan.

**If they ask "why multiply instead of add?"** — because a sum lets strong
localisation alone keep a stalled loop alive, which is exactly what the policy
exists to escape (MAST's most common failure mode, step repetition). Refinement
needs feedback that *can be acted on* **and** evidence that acting on it is
*doing something*. Lose either and I = 0. There is a test for this:
`test_strong_localisation_cannot_keep_a_stalled_trajectory_alive`.

### C2. The budget-matched control the literature omits

Adaptive orchestration is argued for on **compute efficiency**. Almost nobody
compares it against a single agent at **equal compute**. We do: condition A+
gets exactly the token budget condition D spent *on that same task*, and is
scored only after its answer is locked in, so the validator never helps it
choose.

> "A multi-agent system that makes five calls where the baseline makes one will
> win. That tells you nothing about the architecture. We held the spend equal."

### C3. A benchmark stratified without circularity

60 tasks, three families chosen because their verifiers differ in strength.
Every task's difficulty label comes from **its own reference solution** —
syntax-tree size, Spider's query-component rubric, count of reasoning steps —
never from how any condition performed. Stratifying on measured difficulty
would mean condition A's own success selected the tasks it is judged on.

Results are reported **per stratum**, so a ceiling effect is visible rather than
averaged away.

### C4. Measurement discipline, enforced in code

- The metrics module **refuses** to aggregate runs made with the offline provider.
- The benchmark is identified by a SHA-256 checked by a test.
- Every figure in Chapter 6 is generated by `tools/make_results.py` from the
  traces. No number is typed by hand.
- Removed rows go to `traces/arbiter60.removed.jsonl` **with the reason**, never
  silently deleted.

---

## 4. "Why should we give marks?" — the five defects

This is the strongest card in the deck, and most students have nothing like it.
Each defect was found **by measurement, not by reading code**, and three of them
changed the design.

### D1. Our adaptive condition had silently become the baseline

Condition D lost to condition B on a task B solved. The planner's *reasoning*
was right — a code task has strong automatic tests, so it does not need a
critic — but it requested `max_iterations = 1`, on every code task, every time.
D generated once, threw away the executed-test feedback it had just called
trustworthy, and collapsed into the one-shot baseline. **It could not have beaten
B, by construction.**

The fault was in our prompt. It asked for cost-awareness without saying that
**roles and iterations do not cost the same way**:

| | Cost |
|---|---|
| A **role** | one model call on *every* task, needed or not |
| An **iteration** | nothing unless the attempt fails — the budget is a ceiling, not a plan |

Allowing four iterations on a task solved first time costs exactly what allowing
one costs. **Refusing an iteration is therefore never the cheaper choice.**

### D2. A correct solution was penalised for its function's name

Verifying the new benchmark against its own MBPP+ reference answers showed one
task scoring 0.75 with the *official correct* solution. The function is called
`check_occurences`. Our harness collects every global starting `check_` as a
test case — so the solution's own function was called with no arguments and
counted as a failing test.

> "A benchmark is a measuring instrument before it is a dataset. We check ours
> against itself, which is the only reason we found this."

### D3. A rate limit read as a spent daily quota — 905 bad rows

The first full sweep reported itself **complete in 30 seconds** with 996 rows.
905 of them were failures with **zero model calls**.

Google returns HTTP 429 for both a per-minute rate limit and an exhausted daily
quota. Our code told them apart by searching for the word *"quota"* — but the
per-minute message contains it too (*"Quota exceeded for quota metric…"*). The
first burst past the per-minute limit retired our only key for the day.

Worse: the loop caught **every** exception around a model call and wrote it to
the dataset as a failed run. An infrastructure failure was being recorded as an
experimental result.

Fix: classify on Google's own quota id (`PerDay` vs `PerMinute`); treat an
unrecognised 429 as retryable, because waiting costs seconds and retiring a key
costs the sweep; let quota exhaustion **propagate** so the runner checkpoints
and stops; and stop counting an `error` run as completed so resume retries it.

### D4. A rule that was biased against our own contribution

Condition E re-sampled a maths task, drew the same answer by chance, and cycle
detection halted the run after 2 of its 5 permitted iterations. That rule is
right for refinement (regenerating the same output from the same feedback means
you are stuck) and **wrong for an independent draw** — and condition A+ draws
duplicates freely without penalty.

> "Left alone, it would have truncated our own proposed condition relative to
> the baseline we are comparing it against. We found it and removed it."

**Say this one out loud.** Reporting a bug that was flattering to your own result
is the clearest evidence of integrity a panel will hear all day.

---

### D5. A quota outage was being counted as evidence for us

**Symptom.** Condition A+ finished with 180 rows in the trace but the pass-rate
table reported 122. Two numbers that describe the same condition disagreed.

**Real cause.** Fifty-eight A+ runs had died mid-run when the last API key hit
its daily quota, and were written to the trace with `stop_reason = "error"`.
The pass-rate code skipped them. The paired-comparison code did not — and
because McNemar intersects on `(task_id, seed)` keys, every one of those rows
entered the test as *condition A+ failed this task*. The headline RQ1
comparison read 64–0 against the budget-matched baseline. After the fix it
reads 11–0.

**Why it matters more than the other four.** The bug inflated our own
headline, in our favour, by a factor of about five. Nothing in the output
looked wrong: the tables were self-consistent, the p-values were small, the
story was flattering. It was caught only because the pair count and the run
count for the same condition did not match.

**Fix.** `stop_reason == "error"` rows are excluded in
`outcomes_by_condition` and in `make_results.py`, with a printed count of what
was dropped. The runner already skipped them when resuming, so they are
retried rather than lost — the analysis now treats them the same way the
runner does: missing data, never a failed attempt.

**If asked what you learned:** an infrastructure failure must never be able to
enter a dataset as a result. We had already written that sentence in Chapter 7
after defect D3, and it happened again in a different code path — which is why
the invariant now lives in the statistics layer, not in a comment.

---

## 5. "The project already existed — what did *you* do?"

Be precise about what is prior art. Claiming less makes the rest credible.

| Not ours | Ours |
|---|---|
| Multi-agent refinement (Self-Refine, Reflexion) | The signal gate and its localisation × recency measure |
| Adaptive orchestration (surveyed subfield) | The budget-matched comparison of it |
| Execution-based validation (AgentCoder) | The three-rung verifier ladder as an *independent variable* |
| MBPP+, GSM8K, Spider's rubric | ARBITER-60: frozen, digest-identified, non-circularly stratified |
| MAST taxonomy | Rule-based classification of our own failures against it |

> "We claim no novel architecture. We claim a mechanism, a control, a benchmark
> and a result."

---

## 6. Hostile questions, with answers

**"Your benchmark is only 60 tasks."**
> "Yes, and the confidence intervals in every table say so — we print them
> rather than hide them. The limit was free API quota, not design: the runner is
> resumable and the analysis reads only traces, so the same protocol runs on 600
> tasks unchanged. We would rather report a wide interval honestly than a point
> estimate that implies precision we do not have."

**"What if your result is negative — the gate doesn't help?"**
> "Then we report that. A negative result on a pre-registered question is a
> valid result, and it would still be the first budget-matched measurement of
> adaptive orchestration. We fixed τ before the sweep and did not tune it
> afterwards, precisely so we could not manufacture a positive."

**"MBPP and GSM8K are in the model's training data."**
> "Almost certainly, and it inflates the absolute pass rates. It should not bias
> the *comparison*, because every condition faces the same tasks. We list it as
> a threat to validity in Section 6.10 rather than leaving you to find it."

**"Isn't the SQL family just made up by you?"**
> "The questions are ours; the grading is not. Spider's databases ship as a
> large archive behind a web download that cannot be scripted or committed, so a
> Spider-based family would not have been reproducible by anyone reading the
> report. We wrote questions against Chinook — a public MIT-licensed database
> that downloads deterministically — and graded them by Spider's own published
> component rubric. Every reference query is executed at build time and rejected
> if it errors, returns nothing, or is non-deterministic. Three of our first
> thirty-three were rejected that way."

**"Why not use AutoGen / LangGraph / CrewAI?"**
> "Because the orchestration logic is the object of study. A framework that can
> build arbitrary agent conversations makes it very hard to attribute a result
> to any one design decision. Our whole loop is one readable file, and all six
> conditions are that same loop under different configuration — which is what
> lets us say that B and E differ in exactly one respect."

**"Your critic agent is useless then?"**
> "On code, mostly yes — and that is the finding, not an apology. Executed tests
> are strictly better feedback than an opinion. The critic earns its call where
> there is no executable verifier, and condition C exists to measure how often
> it is wrong when it matters. Watch for the FALSE ACCEPT label in the demo."

**"Who did what?"**
> Appendix I, and it is attributable in the git history. Gautam: orchestration,
> budget governor, the gate, provider layer, interface, deployment. Chirag:
> role library, prompt design, the adaptive planner and its cost model, test
> designer. Aniket: benchmark construction, the three validators, sandbox,
> runner, metrics and statistics.

---

### "Your own mechanism didn't beat the baseline. Why is that a project?"

Because the question was whether gating on verifier localisation pays, and we
answered it with a controlled measurement instead of a claim. The gate beats
the sampling endpoint significantly and ties the refinement one; its honest
claim is cost, not accuracy. And the reason it goes no further is a finding in
its own right — refinement helped most where the verifier said least, which
inverts the premise we took from Huang et al. A pre-registered hypothesis that
was tested and corrected is worth more than one quietly adjusted to fit. The
literature review submitted with the report states the narrowed claim, names
VRR-Stop and the 2026 confidence-gated controllers as the closest prior work,
and says precisely which part of our novelty survives contact with them.

---

## 7. The demo — what to point at, in order

1. **Pick condition E, code family, type a task.** Not scripted — they can type
   their own.
2. **Point at the `TEST_DESIGNER` card.** "It writes the tests before it writes
   the solution, so we are not limited to problems we already had answers for."
3. **Point at `PYTHON_EXEC score=0.80`.** "That is a subprocess, not an opinion.
   Four of five tests passed — graded, not pass/fail, because the loop has to
   tell 'nearly right' from 'stuck'."
4. **Point at the purple `SIGNAL GATE` card.** "`localisation 1.00 × recency
   1.00 = I 1.00 ≥ τ 0.35 → refine`. That is our contribution, and it shows its
   arithmetic so you can check it rather than trust it."
5. **Switch family to maths and run again.** "Same code, same task shape.
   Localisation is 0.00, so the gate re-samples instead of refining — nobody
   configured that per family; it follows from what the validator could say."
6. **Open the Results tab.** "Computed from the trace file on request. There is
   no results database; the page cannot show a number the traces do not support."

**Before you walk in — check the key.** `.env` currently has the *same* key in
`ARBITER_GEMINI_KEYS` and `ARBITER_DEMO_KEY`, which defeats the whole point of
the reserved key: a benchmark run can spend the demo's daily quota. Put a
different key in `ARBITER_DEMO_KEY`, and do **not** run `tools/run_sweep.py`
on the day of the viva. Verify with:

```bash
curl -s localhost:8000/api/health     # live_mode_available must be true
```

**Two fallbacks, in order, if the live run fails:**

1. **Replay** — `/api/replay?trace=demo.jsonl` re-streams a stored run with its
   original timing and is labelled as a replay on screen.
2. **Mock mode** — `"mock": true` runs the whole loop, gate included, against
   the offline provider with no API key at all.

Never bluff a live run. Saying "the free-tier quota is spent, here is the same
run replayed from its recorded trace" costs nothing; being caught pretending
costs everything.

---

## 8. Numbers to have in your head

Run this the morning of the viva and memorise the top row:

```bash
python -m arbiter.bench.stats traces/arbiter60.jsonl
```

| Thing | Value |
|---|---|
| Tasks / conditions / seeds | 60 / 6 / 3 |
| Pass rate A / A+ / B / D / E | 77.8% / 78.7% / 83.3% / 88.9% / 84.4% |
| Tokens per solved task, A / E / D / A+ | 472 / 846 / 1,164 / 1,473 |
| **D vs A+** (the controlled comparison) | **11–0 of 122 (p <0.001)** |
| B vs A+ (refinement alone) | 6–1 of 122 (p 0.125) — not significant |
| E vs A+ / E vs B | 8–0 of 122 (p 0.008) / 4–2 of 180 (p 0.688) |
| Gate: refine share code / SQL / maths | 100% / 27% / 0% |
| Benchmark digest | `arbiter60.manifest.json` |
| Offline tests | 94, no API key needed |
| Lines of code | ~2,000, no agent framework |
| Live demo | `arbiter-gules-two.vercel.app` |

**The three sentences to have ready.**

1. *Does the gain survive the control?* Yes for adaptation — D beats the
   budget-matched single agent 11–0 of 122 (p <0.001) — and no for refinement on its
   own, which is the more interesting half: B vs A+ is not significant.
2. *Did your gate work?* The mechanism does exactly what it was specified to
   do — 100% refine on code, 27% on SQL, 0% on maths, from the validators' own
   declarations. On accuracy it beats the sampling endpoint and ties the
   refinement one, so what it earns is efficiency, not accuracy.
3. *What surprised you?* Refinement helped most on maths — the family whose
   verifier can only say "wrong" — which is exactly where our gate refuses to
   refine. Localisation says whether refinement *can* act; headroom says
   whether anything is left to act on. We read only the first.

---

## 9. What *not* to say

- Do not claim a novel architecture. You do not have one and do not need one.
- Do not call the critic "validation". It is an opinion; execution is validation.
- Do not hide the wide confidence intervals — lead with them. It reads as
  competence, not weakness.
- Do not say "the system always improves the answer". It does not, and the
  report says where it does not.
