"""Statistics for the comparison table.

Sixty tasks across three families is a small benchmark, and a small benchmark
reported as bare percentages invites a conclusion it cannot support. Every
number this project claims therefore comes with an interval, and every
comparison between two conditions is tested on the *same* tasks rather than on
two independent-looking columns.

Three choices worth defending:

Wilson intervals, not normal-approximation ones. With twenty tasks per family
a pass rate near 0 or 1 is common, and the normal approximation produces
intervals that extend past the ends of the scale there.

The exact McNemar test, not a two-sample proportion test. Every condition is
run on the identical task-and-seed pairs, so the comparison is paired. A
two-sample test throws that pairing away and loses most of the power the
design was built to get. The exact binomial form is used rather than the
chi-squared approximation because the number of discordant pairs is usually
small, which is where the approximation is worst.

Holm correction over the comparison family. Several pairs of conditions are
compared on the same data, so the per-comparison error rate is not the error
rate of the set. Holm is used rather than Bonferroni because it is uniformly
more powerful and no less valid.

Nothing here is estimated or interpolated: if the data for a cell is missing,
the cell is empty.
"""

from __future__ import annotations

import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Optional

from arbiter.bench.metrics import _is_mock, load_runs

def exact_binomial_two_sided(successes: int, n: int) -> float:
    """Two-sided exact binomial p-value against p = 0.5.

    This is the only inferential test the project needs, because McNemar's
    exact test *is* a binomial test on the discordant pairs with p = 0.5. At
    that probability the distribution is symmetric, so the two-sided p-value is
    twice the smaller tail, capped at one -- which `math.comb` computes exactly
    in a few lines.

    Written out rather than imported so that nothing here depends on SciPy. The
    results page is served by the same serverless function that runs the
    orchestrator, and pulling a numerical stack into that deployment to perform
    one binomial test would be a poor trade. The implementation is checked
    against `scipy.stats.binomtest` in the test suite, where SciPy is available.
    """
    if n <= 0:
        return 1.0
    tail = min(successes, n - successes)
    cumulative = sum(math.comb(n, k) for k in range(tail + 1))
    return min(1.0, 2.0 * cumulative / (2**n))


BOOTSTRAP_SAMPLES = 10_000
BOOTSTRAP_SEED = 20261129


# ----------------------------------------------------------------- intervals


def wilson(successes: int, n: int, z: float = 1.959963985) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion, default 95%."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1.0 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = (z / denom) * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return (max(0.0, centre - half), min(1.0, centre + half))


def bootstrap_mean_ci(
    values: list[float], *, samples: int = BOOTSTRAP_SAMPLES, alpha: float = 0.05
) -> Optional[tuple[float, float]]:
    """Percentile bootstrap interval for a mean.

    Used for token counts, whose distribution is right-skewed -- a few hard
    tasks run the full iteration budget -- so a symmetric interval around the
    mean would misdescribe it.
    """
    if len(values) < 2:
        return None
    rng = random.Random(BOOTSTRAP_SEED)
    n = len(values)
    means = []
    for _ in range(samples):
        means.append(statistics.fmean(rng.choices(values, k=n)))
    means.sort()
    lo = means[int((alpha / 2) * samples)]
    hi = means[min(samples - 1, int((1 - alpha / 2) * samples))]
    return (lo, hi)


# ------------------------------------------------------------- paired testing


def mcnemar(
    a_outcomes: dict[tuple[str, int], bool],
    b_outcomes: dict[tuple[str, int], bool],
) -> dict[str, Any]:
    """Exact McNemar test between two conditions on their shared pairs.

    `b` counts pairs the first condition solved and the second did not;
    `c` counts the reverse. Pairs both solved or both failed carry no
    information about a difference and are excluded by construction -- which
    is the whole point of pairing.
    """
    shared = sorted(set(a_outcomes) & set(b_outcomes))
    only_a = sum(1 for k in shared if a_outcomes[k] and not b_outcomes[k])
    only_b = sum(1 for k in shared if b_outcomes[k] and not a_outcomes[k])
    discordant = only_a + only_b

    result: dict[str, Any] = {
        "n_pairs": len(shared),
        "only_first": only_a,
        "only_second": only_b,
        "discordant": discordant,
        "p_value": None,
    }
    if discordant == 0:
        return result
    result["p_value"] = exact_binomial_two_sided(only_a, discordant)
    return result


def holm(pvalues: dict[str, Optional[float]]) -> dict[str, Optional[float]]:
    """Holm-Bonferroni adjusted p-values, keyed the same way as the input."""
    usable = {k: v for k, v in pvalues.items() if v is not None}
    if not usable:
        return dict.fromkeys(pvalues)
    ordered = sorted(usable.items(), key=lambda kv: kv[1])
    m = len(ordered)
    adjusted: dict[str, Optional[float]] = dict.fromkeys(pvalues)
    running = 0.0
    for i, (key, p) in enumerate(ordered):
        value = min(1.0, (m - i) * p)
        running = max(running, value)  # enforce monotonicity
        adjusted[key] = running
    return adjusted


# ------------------------------------------------------------------- joining


def load_strata(dataset: str | Path) -> dict[str, dict[str, Any]]:
    """task_id -> its benchmark metadata, so runs can be grouped by stratum.

    The stratum lives in the dataset rather than in the trace, deliberately:
    a run records what happened, and the difficulty label is a property of the
    task that was fixed before any run existed.
    """
    path = Path(dataset)
    if not path.exists():
        return {}
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        out[row["task_id"]] = row.get("meta", {})
    return out


def outcomes_by_condition(
    runs: Iterable[dict[str, Any]]
) -> dict[str, dict[tuple[str, int], bool]]:
    """condition -> {(task_id, seed): solved}."""
    table: dict[str, dict[tuple[str, int], bool]] = defaultdict(dict)
    for r in runs:
        if _is_mock(r):
            continue
        # An infrastructure error is missing data, never a failed attempt.
        # Left in, it enters the paired tests as a loss for its condition,
        # which is the most damaging possible way to mishandle it: the pair
        # exists, so the test counts it, and a quota outage reads as evidence.
        if r.get("stop_reason") == "error":
            continue
        table[r.get("condition", "?")][(r["task_id"], r.get("seed", 0))] = bool(
            r.get("passed")
        )
    return dict(table)


# ------------------------------------------------------------------ summaries


def describe(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Pass rate with a Wilson interval, plus cost with a bootstrap interval."""
    runs = [r for r in runs if not _is_mock(r)]
    if not runs:
        return {"n": 0}

    solved = sum(1 for r in runs if r.get("passed"))
    tokens = [float(r.get("total_tokens", 0)) for r in runs]
    lo, hi = wilson(solved, len(runs))
    token_ci = bootstrap_mean_ci(tokens)

    out: dict[str, Any] = {
        "n": len(runs),
        "solved": solved,
        "pass_rate": solved / len(runs),
        "pass_lo": lo,
        "pass_hi": hi,
        "mean_score": statistics.fmean(r.get("best_score", 0.0) for r in runs),
        "mean_tokens": statistics.fmean(tokens),
        "tokens_lo": token_ci[0] if token_ci else None,
        "tokens_hi": token_ci[1] if token_ci else None,
        "mean_calls": statistics.fmean(float(r.get("llm_calls", 0)) for r in runs),
        "mean_iters": statistics.fmean(float(r.get("iterations", 0)) for r in runs),
        "resamples": sum(int(r.get("resamples", 0)) for r in runs),
        "tokens_per_solve": (sum(tokens) / solved) if solved else None,
    }
    return out


def group(
    runs: Iterable[dict[str, Any]], *keys: str, strata: Optional[dict] = None
) -> dict[tuple, dict[str, Any]]:
    """Describe runs grouped by any combination of condition/family/stratum."""
    buckets: dict[tuple, list] = defaultdict(list)
    for r in runs:
        if _is_mock(r):
            continue
        parts = []
        for key in keys:
            if key == "stratum":
                meta = (strata or {}).get(r["task_id"], {})
                parts.append(meta.get("stratum", "?"))
            else:
                parts.append(r.get(key, "?"))
        buckets[tuple(parts)].append(r)
    return {k: describe(v) for k, v in sorted(buckets.items(), key=lambda kv: str(kv[0]))}


# -------------------------------------------------------------------- display

CONDITION_ORDER = ["A", "A+", "B", "C", "D", "E"]


def _sort_conditions(names: Iterable[str]) -> list[str]:
    known = [c for c in CONDITION_ORDER if c in set(names)]
    rest = sorted(n for n in names if n not in set(CONDITION_ORDER))
    return known + rest


def main_table(runs: list[dict[str, Any]]) -> str:
    rows = group(runs, "condition")
    lines = [
        "| Condition | n | Pass rate | 95% CI | Mean score | "
        "Mean tokens | Tokens/solve | Calls | Iters |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for cond in _sort_conditions(k[0] for k in rows):
        s = rows[(cond,)]
        if not s["n"]:
            continue
        tps = s["tokens_per_solve"]
        lines.append(
            f"| {cond} | {s['n']} | {s['pass_rate']:.1%} | "
            f"[{s['pass_lo']:.1%}, {s['pass_hi']:.1%}] | {s['mean_score']:.3f} | "
            f"{s['mean_tokens']:.0f} | {tps:.0f} | "
            f"{s['mean_calls']:.1f} | {s['mean_iters']:.1f} |"
            if tps is not None
            else f"| {cond} | {s['n']} | {s['pass_rate']:.1%} | "
            f"[{s['pass_lo']:.1%}, {s['pass_hi']:.1%}] | {s['mean_score']:.3f} | "
            f"{s['mean_tokens']:.0f} | -- | "
            f"{s['mean_calls']:.1f} | {s['mean_iters']:.1f} |"
        )
    return "\n".join(lines)


def family_table(runs: list[dict[str, Any]]) -> str:
    rows = group(runs, "family", "condition")
    lines = [
        "| Family | Condition | n | Pass rate | 95% CI | Mean tokens | Tokens/solve |",
        "|---|---|---|---|---|---|---|",
    ]
    for family in ("code", "sql", "math"):
        conds = [k[1] for k in rows if k[0] == family]
        for cond in _sort_conditions(conds):
            s = rows[(family, cond)]
            if not s["n"]:
                continue
            tps = f"{s['tokens_per_solve']:.0f}" if s["tokens_per_solve"] else "--"
            lines.append(
                f"| {family} | {cond} | {s['n']} | {s['pass_rate']:.1%} | "
                f"[{s['pass_lo']:.1%}, {s['pass_hi']:.1%}] | "
                f"{s['mean_tokens']:.0f} | {tps} |"
            )
    return "\n".join(lines)


def stratum_table(runs: list[dict[str, Any]], strata: dict) -> str:
    rows = group(runs, "stratum", "condition", strata=strata)
    lines = [
        "| Stratum | Condition | n | Pass rate | 95% CI | Mean tokens |",
        "|---|---|---|---|---|---|",
    ]
    for stratum in ("easy", "medium", "hard"):
        conds = [k[1] for k in rows if k[0] == stratum]
        for cond in _sort_conditions(conds):
            s = rows[(stratum, cond)]
            if not s["n"]:
                continue
            lines.append(
                f"| {stratum} | {cond} | {s['n']} | {s['pass_rate']:.1%} | "
                f"[{s['pass_lo']:.1%}, {s['pass_hi']:.1%}] | {s['mean_tokens']:.0f} |"
            )
    return "\n".join(lines)


# The comparisons the research questions actually ask. Stated here rather than
# chosen after looking at the results, so the Holm correction is applied over a
# pre-declared family of tests and not over whichever pairs looked promising.
COMPARISONS = [
    ("D", "A+", "adaptive orchestration against a budget-matched single agent"),
    ("D", "A", "adaptive orchestration against one-shot"),
    ("B", "A+", "plain refinement against budget-matched sampling"),
    ("E", "D", "signal-gated refinement against adaptive orchestration"),
    ("E", "A+", "signal-gated refinement against budget-matched sampling"),
    ("E", "B", "signal-gated refinement against unconditional refinement"),
]


def comparison_table(runs: list[dict[str, Any]]) -> str:
    outcomes = outcomes_by_condition(runs)
    raw: dict[str, Optional[float]] = {}
    details: dict[str, dict] = {}
    for first, second, _ in COMPARISONS:
        key = f"{first} vs {second}"
        if first not in outcomes or second not in outcomes:
            continue
        result = mcnemar(outcomes[first], outcomes[second])
        details[key] = result
        raw[key] = result["p_value"]

    adjusted = holm(raw)
    lines = [
        "| Comparison | Pairs | Only first | Only second | p (exact McNemar) | "
        "p (Holm) | What it tests |",
        "|---|---|---|---|---|---|---|",
    ]
    for first, second, question in COMPARISONS:
        key = f"{first} vs {second}"
        if key not in details:
            continue
        d = details[key]
        p = d["p_value"]
        pa = adjusted.get(key)
        lines.append(
            f"| {key} | {d['n_pairs']} | {d['only_first']} | {d['only_second']} | "
            f"{'--' if p is None else f'{p:.4f}'} | "
            f"{'--' if pa is None else f'{pa:.4f}'} | {question} |"
        )
    return "\n".join(lines)


def gate_table(runs: list[dict[str, Any]]) -> str:
    """What the gate actually decided, per family. Condition E only."""
    counts: dict[tuple[str, str], int] = defaultdict(int)
    info: dict[str, list[float]] = defaultdict(list)
    for r in runs:
        if _is_mock(r) or not str(r.get("condition", "")).startswith("E"):
            continue
        family = r.get("family", "?")
        for event in r.get("trace", []):
            if event.get("kind") != "gate":
                continue
            data = event.get("data", {})
            counts[(family, data.get("decision", "?"))] += 1
            if isinstance(data.get("informativeness"), (int, float)):
                info[family].append(float(data["informativeness"]))

    if not counts:
        return "_No gate decisions recorded yet._"

    lines = [
        "| Family | Gate decisions | Refine | Re-sample | Mean informativeness |",
        "|---|---|---|---|---|",
    ]
    for family in ("code", "sql", "math"):
        refine = counts.get((family, "refine"), 0)
        resample = counts.get((family, "resample"), 0)
        total = refine + resample
        if not total:
            continue
        mean_i = statistics.fmean(info[family]) if info[family] else 0.0
        lines.append(
            f"| {family} | {total} | {refine} ({refine/total:.0%}) | "
            f"{resample} ({resample/total:.0%}) | {mean_i:.3f} |"
        )
    return "\n".join(lines)


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="ARBITER statistics")
    ap.add_argument("trace", nargs="?", default="traces/arbiter60.jsonl")
    ap.add_argument(
        "--dataset", default="arbiter/bench/datasets/arbiter60.jsonl"
    )
    args = ap.parse_args()

    runs = load_runs(args.trace)
    strata = load_strata(args.dataset)
    real = [r for r in runs if not _is_mock(r)]
    print(f"{len(real)} non-mock runs from {args.trace}\n")
    if not real:
        print("nothing to summarise yet")
        return

    print("## By condition\n")
    print(main_table(real))
    print("\n## By family and condition\n")
    print(family_table(real))
    if strata:
        print("\n## By difficulty stratum\n")
        print(stratum_table(real, strata))
    print("\n## Paired comparisons\n")
    print(comparison_table(real))
    print("\n## Gate behaviour (condition E)\n")
    print(gate_table(real))


if __name__ == "__main__":
    main()
