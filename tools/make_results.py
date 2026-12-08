"""Generate every table and figure in Chapter 6 from the execution traces.

    python tools/make_results.py

No number in the results chapter is typed by hand. This script reads
`traces/arbiter60.jsonl`, writes LaTeX tables to
`docs/report/generated/tables.tex` and figures to `docs/report/assets/`, and
the chapter `\\input`s the first and includes the second. Re-running it after
more of the sweep completes updates the report; there is no second place where
a figure could disagree with the traces.

It also writes `generated/facts.tex`, a set of macros for the handful of
numbers the prose needs to quote inline, so that a sentence like "condition D
spent 3.0 times the tokens" cannot drift away from the table above it.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from arbiter.bench import failures as fail  # noqa: E402
from arbiter.bench.metrics import _is_mock, load_runs  # noqa: E402
from arbiter.bench.stats import (  # noqa: E402
    COMPARISONS,
    describe,
    group,
    holm,
    load_strata,
    mcnemar,
    outcomes_by_condition,
)

OUT_TEX = ROOT / "docs" / "report" / "generated"
OUT_FIG = ROOT / "docs" / "report" / "assets"
ORDER = ["A", "A+", "B", "C", "D", "E"]

# Matched to the report: Times text, restrained colour, white background.
plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Nimbus Roman", "DejaVu Serif"],
        "font.size": 9,
        "axes.labelsize": 9,
        "axes.titlesize": 9.5,
        "xtick.labelsize": 8.5,
        "ytick.labelsize": 8.5,
        "legend.fontsize": 8.5,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "grid.linewidth": 0.5,
        "figure.dpi": 200,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.02,
    }
)

BLUE = "#1F3C88"
GREY = "#55606E"
GREEN = "#0F6B3F"
AMBER = "#9A6400"
PALETTE = {
    "A": GREY, "A+": "#8A94A6", "B": "#4A6FA5",
    "C": AMBER, "D": BLUE, "E": GREEN,
}


def placeholder(path: Path, message: str) -> None:
    """Write a figure that says plainly that its data is not in yet.

    The alternative -- not writing the file -- makes the report fail to build
    while the sweep is still running, and tempts someone to comment the figure
    out and forget it. A visible placeholder cannot be forgotten.
    """
    fig, ax = plt.subplots(figsize=(5.4, 1.5))
    ax.axis("off")
    ax.text(0.5, 0.5, message, ha="center", va="center", fontsize=9,
            color="#A32015",
            bbox=dict(boxstyle="round,pad=0.6", fc="#FDECEA", ec="#A32015",
                      lw=0.8))
    fig.savefig(path)
    plt.close(fig)


def esc(text: str) -> str:
    return (
        str(text)
        .replace("\\", r"\textbackslash{}")
        .replace("&", r"\&")
        .replace("%", r"\%")
        .replace("_", r"\_")
        .replace("#", r"\#")
    )


def present(names) -> list[str]:
    known = [c for c in ORDER if c in set(names)]
    return known + sorted(n for n in names if n not in set(ORDER))


# ------------------------------------------------------------------- tables


def tbl_main(runs) -> str:
    rows = {k[0]: v for k, v in group(runs, "condition").items()}
    out = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Measured results by condition. Every condition ran on the "
        r"identical tasks and seeds. Pass rates carry 95\% Wilson intervals; "
        r"tokens per solve is total spend divided by tasks actually solved, "
        r"which is the figure a cost-efficiency claim must rest on.}",
        r"\label{tab:main}",
        r"\small",
        r"\begin{tabular}{@{}lrrcrrrr@{}}",
        r"\toprule",
        r"\textbf{Cond.} & \textbf{$n$} & \textbf{Pass} & \textbf{95\% CI} & "
        r"\textbf{Score} & \textbf{Tokens} & \textbf{Tok/solve} & \textbf{Calls}\\",
        r"\midrule",
    ]
    for c in present(rows):
        s = rows[c]
        if not s.get("n"):
            continue
        tps = f"{s['tokens_per_solve']:.0f}" if s["tokens_per_solve"] else "--"
        bold = r"\bfseries " if c == "E" else ""
        out.append(
            f"{bold}{esc(c)} & {s['n']} & {s['pass_rate']:.1%} & "
            f"[{s['pass_lo']:.0%}, {s['pass_hi']:.0%}] & {s['mean_score']:.3f} & "
            f"{s['mean_tokens']:.0f} & {tps} & {s['mean_calls']:.1f}\\\\".replace(
                "%", r"\%"
            )
        )
    out += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(out)


def tbl_family(runs) -> str:
    rows = group(runs, "family", "condition")
    out = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Results by task family. The families are ordered by how "
        r"precisely their verifier can localise a failure: executed tests name "
        r"the failing check, a SQL result set shows only that the rows are "
        r"wrong, and an answer match says nothing but \emph{wrong}. This table "
        r"answers RQ2.}",
        r"\label{tab:family}",
        r"\small",
        r"\begin{tabular}{@{}llrrcrr@{}}",
        r"\toprule",
        r"\textbf{Family} & \textbf{Cond.} & \textbf{$n$} & \textbf{Pass} & "
        r"\textbf{95\% CI} & \textbf{Tokens} & \textbf{Tok/solve}\\",
        r"\midrule",
    ]
    for fam, label in (("code", "code (strong)"), ("sql", "sql (medium)"),
                       ("math", "math (weak)")):
        conds = present([k[1] for k in rows if k[0] == fam])
        for i, c in enumerate(conds):
            s = rows[(fam, c)]
            if not s.get("n"):
                continue
            tps = f"{s['tokens_per_solve']:.0f}" if s["tokens_per_solve"] else "--"
            name = label if i == 0 else ""
            out.append(
                f"{name} & {esc(c)} & {s['n']} & {s['pass_rate']:.1%} & "
                f"[{s['pass_lo']:.0%}, {s['pass_hi']:.0%}] & "
                f"{s['mean_tokens']:.0f} & {tps}\\\\".replace("%", r"\%")
            )
        out.append(r"\addlinespace")
    out += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(out)


def tbl_stratum(runs, strata) -> str:
    rows = group(runs, "stratum", "condition", strata=strata)
    out = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Results by difficulty stratum. Each label was fixed from a "
        r"property of the task's own reference solution before any run "
        r"happened, so stratifying and then comparing conditions within a "
        r"stratum is not circular.}",
        r"\label{tab:stratum}",
        r"\small",
        r"\begin{tabular}{@{}llrrcr@{}}",
        r"\toprule",
        r"\textbf{Stratum} & \textbf{Cond.} & \textbf{$n$} & \textbf{Pass} & "
        r"\textbf{95\% CI} & \textbf{Tokens}\\",
        r"\midrule",
    ]
    for st in ("easy", "medium", "hard"):
        conds = present([k[1] for k in rows if k[0] == st])
        for i, c in enumerate(conds):
            s = rows[(st, c)]
            if not s.get("n"):
                continue
            out.append(
                f"{st if i == 0 else ''} & {esc(c)} & {s['n']} & "
                f"{s['pass_rate']:.1%} & [{s['pass_lo']:.0%}, {s['pass_hi']:.0%}] & "
                f"{s['mean_tokens']:.0f}\\\\".replace("%", r"\%")
            )
        out.append(r"\addlinespace")
    out += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(out)


def tbl_comparisons(runs) -> tuple[str, dict]:
    outcomes = outcomes_by_condition(runs)
    raw, rows = {}, []
    for first, second, question in COMPARISONS:
        if first not in outcomes or second not in outcomes:
            continue
        r = mcnemar(outcomes[first], outcomes[second])
        raw[f"{first} vs {second}"] = r["p_value"]
        rows.append((first, second, question, r))
    adj = holm(raw)

    out = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Paired comparisons. Every condition ran on the same tasks "
        r"and seeds, so these use the exact McNemar test over discordant "
        r"pairs rather than treating the columns as independent. "
        r"\emph{Only first} counts pairs the first condition solved and the "
        r"second did not. $p$ values are Holm-corrected across this "
        r"pre-declared set.}",
        r"\label{tab:comparisons}",
        r"\small",
        r"\begin{tabular}{@{}lrrrrr@{}}",
        r"\toprule",
        r"\textbf{Comparison} & \textbf{Pairs} & \textbf{Only first} & "
        r"\textbf{Only second} & \textbf{$p$} & \textbf{$p$ (Holm)}\\",
        r"\midrule",
    ]
    for first, second, _, r in rows:
        key = f"{first} vs {second}"
        p = r["p_value"]
        pa = adj.get(key)
        out.append(
            f"{esc(first)} vs {esc(second)} & {r['n_pairs']} & "
            f"{r['only_first']} & {r['only_second']} & "
            f"{'--' if p is None else f'{p:.3f}'} & "
            f"{'--' if pa is None else f'{pa:.3f}'}\\\\"
        )
    out += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    # Carry the Holm-adjusted p back out with each row: the prose macros need
    # the corrected value, and recomputing the correction elsewhere is how two
    # numbers for the same test end up in one document.
    detail = {}
    for a, b, _, r in rows:
        key = f"{a} vs {b}"
        detail[key] = dict(r, p_holm=adj.get(key))
    return "\n".join(out), detail


def gate_stats(runs) -> list[dict]:
    out = []
    for fam in ("code", "sql", "math"):
        refine = resample = 0
        vals: list[float] = []
        for r in runs:
            if r.get("family") != fam or r.get("condition") != "E":
                continue
            for e in r.get("trace", []):
                if e.get("kind") != "gate":
                    continue
                d = e.get("data", {})
                if d.get("decision") == "refine":
                    refine += 1
                else:
                    resample += 1
                if isinstance(d.get("informativeness"), (int, float)):
                    vals.append(float(d["informativeness"]))
        if refine or resample:
            out.append(
                {
                    "family": fam,
                    "refine": refine,
                    "resample": resample,
                    "total": refine + resample,
                    "mean_i": sum(vals) / len(vals) if vals else 0.0,
                }
            )
    return out


def tbl_gate(rows) -> str:
    if not rows:
        return "% no gate decisions recorded\n"
    out = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{What the signal gate decided, by family. The split is not "
        r"configured per family: it follows from how localised each "
        r"validator's feedback turned out to be.}",
        r"\label{tab:gate}",
        r"\small",
        r"\begin{tabular}{@{}lrrrr@{}}",
        r"\toprule",
        r"\textbf{Family} & \textbf{Decisions} & \textbf{Refine} & "
        r"\textbf{Re-sample} & \textbf{Mean $I$}\\",
        r"\midrule",
    ]
    for g in rows:
        out.append(
            f"{g['family']} & {g['total']} & "
            f"{g['refine']} ({g['refine']/g['total']:.0%}) & "
            f"{g['resample']} ({g['resample']/g['total']:.0%}) & "
            f"{g['mean_i']:.3f}\\\\".replace("%", r"\%")
        )
    out += [r"\bottomrule", r"\end{tabular}", r"\end{table}", ""]
    return "\n".join(out)


def tbl_failures(runs) -> str:
    dist = fail.distribution(runs)
    total = sum(dist.values())
    if not total:
        return "% no failures to classify\n"
    out = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Failures classified against the MAST taxonomy. These labels "
        r"are assigned by rules over the recorded stop reason and trace shape, "
        r"not by human annotation, and are reported as an indication of where "
        r"failures concentrate.}",
        r"\label{tab:failures}",
        r"\small",
        r"\begin{tabular}{@{}llrr@{}}",
        r"\toprule",
        r"\textbf{Failure mode} & \textbf{MAST category} & \textbf{$n$} & "
        r"\textbf{Share}\\",
        r"\midrule",
    ]
    for label, n in dist.items():
        cat = fail.RULES.get(label, ("--", ""))[0]
        out.append(
            f"{esc(label.replace('_', ' '))} & {cat} & {n} & "
            f"{n/total:.0%}\\\\".replace("%", r"\%")
        )
    out += [
        r"\midrule",
        f"\\textbf{{Total}} & & \\textbf{{{total}}} & \\\\",
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
    ]
    return "\n".join(out)


# ------------------------------------------------------------------ figures


def fig_pass_by_family(runs) -> None:
    rows = group(runs, "family", "condition")
    fams = ["code", "sql", "math"]
    conds = present({k[1] for k in rows})
    fig, ax = plt.subplots(figsize=(5.6, 2.5))
    width = 0.8 / max(len(conds), 1)
    for i, c in enumerate(conds):
        xs, ys, los, his = [], [], [], []
        for j, f in enumerate(fams):
            s = rows.get((f, c))
            if not s or not s.get("n"):
                continue
            xs.append(j + i * width - 0.4 + width / 2)
            ys.append(100 * s["pass_rate"])
            los.append(max(0.0, 100 * (s["pass_rate"] - s["pass_lo"])))
            his.append(max(0.0, 100 * (s["pass_hi"] - s["pass_rate"])))
        if not xs:
            continue
        ax.bar(xs, ys, width * 0.92, label=c, color=PALETTE.get(c, GREY),
               edgecolor="white", linewidth=0.4)
        ax.errorbar(xs, ys, yerr=[los, his], fmt="none", ecolor="#333",
                    elinewidth=0.7, capsize=1.6)
    ax.set_xticks(range(len(fams)))
    ax.set_xticklabels(["code\n(strong verifier)", "sql\n(medium)",
                        "math\n(weak)"])
    ax.set_ylabel("tasks solved (\\%)")
    ax.set_ylim(0, 108)
    ax.legend(ncol=len(conds), frameon=False, loc="upper center",
              bbox_to_anchor=(0.5, 1.22), columnspacing=1.1, handlelength=1.1)
    fig.savefig(OUT_FIG / "fig-pass-by-family.pdf")
    plt.close(fig)


def fig_cost(runs) -> None:
    rows = {k[0]: v for k, v in group(runs, "condition").items()}
    conds = [c for c in present(rows) if rows[c].get("tokens_per_solve")]
    if not conds:
        placeholder(OUT_FIG / "fig-cost.pdf", "No solved runs recorded yet.")
        return
    fig, ax = plt.subplots(figsize=(5.6, 2.3))
    vals = [rows[c]["tokens_per_solve"] for c in conds]
    ax.bar(range(len(conds)), vals, 0.6,
           color=[PALETTE.get(c, GREY) for c in conds],
           edgecolor="white", linewidth=0.4)
    for i, v in enumerate(vals):
        ax.text(i, v, f"{v:,.0f}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(range(len(conds)))
    ax.set_xticklabels(conds)
    ax.set_ylabel("tokens per task solved")
    ax.set_ylim(0, max(vals) * 1.18)
    fig.savefig(OUT_FIG / "fig-cost.pdf")
    plt.close(fig)


def fig_gate(rows) -> None:
    if not rows:
        placeholder(OUT_FIG / "fig-gate.pdf",
                    "No gate decisions recorded yet: condition E has not run.")
        return
    fig, ax = plt.subplots(figsize=(5.0, 2.0))
    fams = [g["family"] for g in rows]
    ref = [100 * g["refine"] / g["total"] for g in rows]
    res = [100 * g["resample"] / g["total"] for g in rows]
    y = range(len(fams))
    ax.barh(y, ref, 0.55, label="refine", color=BLUE, edgecolor="white",
            linewidth=0.4)
    ax.barh(y, res, 0.55, left=ref, label="re-sample", color="#B9A3E3",
            edgecolor="white", linewidth=0.4)
    for i, g in enumerate(rows):
        ax.text(2, i, f"$\\bar I$ = {g['mean_i']:.2f}", va="center",
                fontsize=8, color="white")
    ax.set_yticks(list(y))
    ax.set_yticklabels(fams)
    ax.set_xlabel("gate decisions (\\%)")
    ax.set_xlim(0, 100)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    ax.legend(ncol=2, frameon=False, loc="upper center",
              bbox_to_anchor=(0.5, 1.30), handlelength=1.1)
    fig.savefig(OUT_FIG / "fig-gate.pdf")
    plt.close(fig)


def fig_tau(runs) -> None:
    """The tau ablation. B and A+ supply the two endpoints for free."""
    rows = {k[0]: v for k, v in group(runs, "condition").items()}
    points = []
    if rows.get("B", {}).get("n"):
        points.append((0.0, rows["B"], "B\n($\\tau$=0)"))
    for name, s in rows.items():
        if name.startswith("E@") and s.get("n"):
            try:
                points.append((float(name[2:]), s, name))
            except ValueError:
                pass
    if rows.get("E", {}).get("n"):
        points.append((0.35, rows["E"], "E\n($\\tau$=0.35)"))
    if rows.get("A+", {}).get("n"):
        points.append((1.0, rows["A+"], "A+\n($\\tau$>1)"))
    points.sort(key=lambda p: p[0])
    if len(points) < 3:
        placeholder(
            OUT_FIG / "fig-tau.pdf",
            "Threshold ablation incomplete: needs conditions B, E and A+.",
        )
        return

    fig, ax = plt.subplots(figsize=(5.4, 2.3))
    xs = [p[0] for p in points]
    ys = [100 * p[1]["pass_rate"] for p in points]
    lo = [max(0.0, 100 * (p[1]["pass_rate"] - p[1]["pass_lo"])) for p in points]
    hi = [max(0.0, 100 * (p[1]["pass_hi"] - p[1]["pass_rate"])) for p in points]
    ax.errorbar(xs, ys, yerr=[lo, hi], marker="o", markersize=4, color=GREEN,
                ecolor="#777", elinewidth=0.7, capsize=2, linewidth=1.2)
    for x, y, (_, _, label) in zip(xs, ys, points):
        ax.annotate(label, (x, y), textcoords="offset points", xytext=(0, 9),
                    ha="center", fontsize=7.5)
    ax.set_xlabel("gate threshold $\\tau$")
    ax.set_ylabel("tasks solved (\\%)")
    ax.set_xlim(-0.08, 1.12)
    fig.savefig(OUT_FIG / "fig-tau.pdf")
    plt.close(fig)


# --------------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", default="traces/arbiter60.jsonl")
    ap.add_argument("--dataset", default="arbiter/bench/datasets/arbiter60.jsonl")
    args = ap.parse_args()

    OUT_TEX.mkdir(parents=True, exist_ok=True)
    OUT_FIG.mkdir(parents=True, exist_ok=True)

    # A row whose stop_reason is "error" is an infrastructure failure -- the
    # API key hit its daily quota part-way through the run -- not a result.
    # The runner already skips these when deciding what to resume, so they are
    # retried rather than lost. They must be skipped here for the same reason:
    # counting a quota failure as the condition failing the task understates
    # that condition and, because the paired tests intersect on task-seed keys,
    # silently converts missing data into evidence against it.
    all_runs = [r for r in load_runs(ROOT / args.trace) if not _is_mock(r)]
    runs = [r for r in all_runs if r.get("stop_reason") != "error"]
    dropped = len(all_runs) - len(runs)
    if dropped:
        by_cond = Counter(r.get("condition") for r in all_runs
                          if r.get("stop_reason") == "error")
        print(f"  skipping {dropped} infrastructure-error row(s): "
              + ", ".join(f"{k} {v}" for k, v in sorted(by_cond.items()))
              + "  (not results; the runner will retry them)")
    strata = load_strata(ROOT / args.dataset)
    if not runs:
        raise SystemExit("no non-mock runs in the trace yet")

    print(f"{len(runs)} runs from {args.trace}")

    gates = gate_stats(runs)
    comparisons_tex, comparison_rows = tbl_comparisons(runs)

    # One file per table, so the chapter can place each where it belongs
    # instead of receiving all six as a block.
    header = "% Generated by tools/make_results.py -- do not edit by hand.\n\n"
    for name, body in (
        ("tbl_main", tbl_main(runs)),
        ("tbl_family", tbl_family(runs)),
        ("tbl_stratum", tbl_stratum(runs, strata)),
        ("tbl_comparisons", comparisons_tex),
        ("tbl_gate", tbl_gate(gates)),
        ("tbl_failures", tbl_failures(runs)),
    ):
        (OUT_TEX / f"{name}.tex").write_text(header + body, encoding="utf-8")

    # Inline facts the prose quotes, so a sentence cannot drift from a table.
    by_cond = {k[0]: v for k, v in group(runs, "condition").items()}
    overall = describe(runs)
    facts = ["% Generated by tools/make_results.py -- do not edit by hand.", ""]

    def macro(name: str, value: str) -> None:
        # Every generated macro is prefixed, because a bare name like \NA or
        # \TokA could collide with something LaTeX or a package already
        # defines, and \newcommand fails loudly rather than quietly when it
        # does.
        facts.append(f"\\newcommand{{\\fact{name}}}{{{value}}}")

    macro("NRuns", f"{len(runs)}")
    macro("NTasks", f"{len({r['task_id'] for r in runs})}")
    macro("NSeeds", f"{len({r.get('seed', 0) for r in runs})}")
    macro("OverallPass", f"{overall['pass_rate']:.1%}".replace("%", r"\%"))
    for c in present(by_cond):
        s = by_cond[c]
        tag = c.replace("+", "Plus").replace("@", "At").replace(".", "")
        macro(f"Pass{tag}", f"{s['pass_rate']:.1%}".replace("%", r"\%"))
        macro(f"Tok{tag}", f"{s['mean_tokens']:,.0f}")
        macro(f"N{tag}", f"{s['n']}")
        if s.get("tokens_per_solve"):
            macro(f"Tps{tag}", f"{s['tokens_per_solve']:,.0f}")
    if by_cond.get("A", {}).get("mean_tokens") and by_cond.get("D", {}).get("mean_tokens"):
        ratio = by_cond["D"]["mean_tokens"] / by_cond["A"]["mean_tokens"]
        macro("DOverARatio", f"{ratio:.1f}")
    for g in gates:
        tag = g["family"].capitalize()
        macro(f"GateRefine{tag}", f"{g['refine']/g['total']:.0%}".replace("%", r"\%"))
        macro(f"GateResample{tag}", f"{g['resample']/g['total']:.0%}".replace("%", r"\%"))
        macro(f"GateMeanI{tag}", f"{g['mean_i']:.2f}")

    # Comparison macros. The verdict sentences in Chapter 6 quote these rather
    # than carrying typed numbers, because a condition that is still running
    # changes its pair count every time the sweep advances -- and a verdict
    # that says "not significant at n = 53" above a table reading n = 116 is
    # worse than no verdict at all. The significance word is generated too,
    # so the prose cannot assert a direction the p value contradicts.
    for key, row in comparison_rows.items():
        tag = (key.replace(" vs ", "vs").replace("+", "Plus")
                  .replace("@", "At").replace(".", "").replace(" ", ""))
        macro(f"Cmp{tag}Pairs", f"{row['n_pairs']}")
        macro(f"Cmp{tag}First", f"{row['only_first']}")
        macro(f"Cmp{tag}Second", f"{row['only_second']}")
        p, ph = row.get("p_value"), row.get("p_holm")
        if p is None:
            macro(f"Cmp{tag}P", "n/a")
            macro(f"Cmp{tag}Holm", "n/a")
            macro(f"Cmp{tag}Verdict", "not testable")
        else:
            # The P macro carries its own relation symbol, because "p = " in
            # the prose plus a value of "< 0.001" prints "p =< 0.001".
            # \ensuremath, not $...$: these are quoted both inside and outside
            # math mode, and a nested $ pair closes the outer one.
            macro(f"Cmp{tag}P",
                  r"\ensuremath{p<0.001}" if p < 0.001
                  else r"\ensuremath{p=" + f"{p:.3f}" + "}")
            macro(f"Cmp{tag}Holm",
                  r"\ensuremath{<0.001}" if (ph or 0) < 0.001 else f"{ph:.3f}")
            macro(f"Cmp{tag}Verdict",
                  "significant" if (ph is not None and ph < 0.05)
                  else "not significant")
    (OUT_TEX / "facts.tex").write_text("\n".join(facts) + "\n", encoding="utf-8")

    fig_pass_by_family(runs)
    fig_cost(runs)
    fig_gate(gates)
    fig_tau(runs)

    print(f"  tables  -> {OUT_TEX} (six files)")
    print(f"  facts   -> {OUT_TEX / 'facts.tex'}")
    print(f"  figures -> {OUT_FIG}")
    print("\nconditions present:", ", ".join(present(by_cond)))
    print("gate decisions:", {g["family"]: g["total"] for g in gates} or "none yet")

    # Written to disk as well as printed, so the slide deck reads the same
    # numbers the report does instead of having them retyped into JavaScript.
    by_fam = {}
    for (fam, cond), s in group(runs, "family", "condition").items():
        if s.get("n"):
            by_fam.setdefault(fam, {})[cond] = {
                "n": s["n"],
                "pass_rate": s["pass_rate"],
                "mean_tokens": s["mean_tokens"],
                "tokens_per_solve": s["tokens_per_solve"],
            }
    summary = {
        "n_runs": len(runs),
        "n_tasks": len({r["task_id"] for r in runs}),
        "n_seeds": len({r.get("seed", 0) for r in runs}),
        "by_condition": {
            c: {
                "n": by_cond[c]["n"],
                "pass_rate": by_cond[c]["pass_rate"],
                "mean_tokens": by_cond[c]["mean_tokens"],
                "tokens_per_solve": by_cond[c]["tokens_per_solve"],
            }
            for c in present(by_cond)
        },
        "by_family": by_fam,
        "gate": gates,
        "comparisons": {
            k: {
                "p_value": v["p_value"],
                "only_first": v["only_first"],
                "only_second": v["only_second"],
                "n_pairs": v["n_pairs"],
            }
            for k, v in comparison_rows.items()
        },
        "failures": fail.distribution(runs),
    }
    (OUT_TEX / "summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )
    print(f"  summary -> {OUT_TEX / 'summary.json'}")


if __name__ == "__main__":
    main()
