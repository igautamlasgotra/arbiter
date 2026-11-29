"""Drive the full ARBITER-60 sweep, in the order the protocol requires.

    python tools/run_sweep.py                  # run everything that is not done
    python tools/run_sweep.py --phases D A B    # a subset
    python tools/run_sweep.py --dry-run        # show what remains, call nothing

Two things make the order non-negotiable.

Condition A+ is budget-matched per task to what condition D actually spent on
that task, so D must finish first or A+ has no budget to match. The runner
reads D's recorded token usage out of the trace file, which is also why both
conditions write to the same file.

The tau ablation runs last because its endpoints are already measured: tau = 0
reduces condition E to condition B and tau > 1 reduces it to condition A+, so
only the interior points cost anything. They are run on the code and maths
families at one seed, which is where the two endpoints differ most.

The whole thing is resumable. Every finished task-run is appended to the trace
immediately and skipped on the next invocation, so when the daily quota runs
out this exits cleanly and re-running the same command continues from there.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from arbiter.bench.metrics import load_runs  # noqa: E402
from arbiter.bench.runner import (  # noqa: E402
    completed_keys,
    condition_label,
    load_tasks,
    run_sweep,
)
from arbiter.config import TRACE_DIR, build_router  # noqa: E402
from arbiter.core.state import Budget  # noqa: E402
from arbiter.orchestrator.gate import DEFAULT_TAU  # noqa: E402

DATASET = "arbiter60"
SEEDS = [0, 1, 2]

# name -> (conditions, seeds, tau, families)
PHASES: list[tuple[str, dict]] = [
    # D first: A+ is matched to its per-task token spend.
    ("D", {"conditions": ["D"], "seeds": SEEDS}),
    ("A", {"conditions": ["A"], "seeds": SEEDS}),
    ("B", {"conditions": ["B"], "seeds": SEEDS}),
    # E before C, deliberately. A sweep this size will not always finish in one
    # day on a free tier, and when it stops the question is which rows exist.
    # E is the condition this project contributes and B is its closest
    # controlled comparison, so those two together are the minimum that makes
    # the study reportable; C is a secondary baseline and the only source of
    # the critic data for RQ3. The first attempt ran out of quota inside C and
    # left E with no rows at all, which is the wrong thing to be missing.
    ("E", {"conditions": ["E"], "seeds": SEEDS}),
    ("A+", {"conditions": ["A+"], "seeds": SEEDS}),
    ("C", {"conditions": ["C"], "seeds": SEEDS}),
    # Interior points of the tau ablation; the endpoints are B and A+.
    ("E@0.70", {"conditions": ["E"], "seeds": [0], "tau": 0.70,
                "families": ["code", "math"]}),
    ("E@0.20", {"conditions": ["E"], "seeds": [0], "tau": 0.20,
                "families": ["code", "math"]}),
]


def remaining(out: Path, tasks, conditions, seeds, tau) -> int:
    done = completed_keys(out)
    labels = [condition_label(c, tau) for c in conditions]
    return sum(
        1
        for s in seeds
        for label in labels
        for t in tasks
        if (t.task_id, label, s) not in done
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="run the ARBITER-60 sweep")
    ap.add_argument("--dataset", default=DATASET)
    ap.add_argument("--out", default=None)
    ap.add_argument("--phases", nargs="+", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-tokens", type=int, default=60_000)
    args = ap.parse_args()

    out = Path(args.out) if args.out else TRACE_DIR / f"{args.dataset}.jsonl"
    all_tasks = load_tasks(args.dataset)
    phases = [p for p in PHASES if not args.phases or p[0] in set(args.phases)]
    if not phases:
        raise SystemExit(f"no phase matched {args.phases}")

    print(f"dataset {args.dataset}: {len(all_tasks)} tasks -> {out}\n")
    plan = []
    for name, spec in phases:
        tasks = all_tasks
        if spec.get("families"):
            wanted = set(spec["families"])
            tasks = [t for t in tasks if t.family.value in wanted]
        left = remaining(
            out, tasks, spec["conditions"], spec["seeds"], spec.get("tau", DEFAULT_TAU)
        )
        plan.append((name, spec, tasks, left))
        total = len(tasks) * len(spec["conditions"]) * len(spec["seeds"])
        print(f"  {name:8s} {total - left:4d}/{total:4d} done, {left:4d} remaining")

    outstanding = sum(p[3] for p in plan)
    print(f"\n{outstanding} task-runs outstanding")
    if args.dry_run:
        return
    if not outstanding:
        print("nothing to do")
        return

    router = build_router()
    print(f"router: {router.stats['keys_total']} key(s)\n")
    started = time.time()

    for name, spec, tasks, left in plan:
        if not left:
            print(f"== {name}: already complete, skipping")
            continue
        tau = spec.get("tau", DEFAULT_TAU)
        print(f"\n== {name}: {left} task-runs (tau={tau})")
        summary = run_sweep(
            tasks,
            router,
            spec["conditions"],
            spec["seeds"],
            out,
            budget=Budget(max_tokens=args.max_tokens),
            tau=tau,
        )
        print(f"   {summary}")
        if summary.get("halted"):
            print(
                "\nAll API keys are out of daily quota. Progress is saved.\n"
                "Re-run this same command after the quota resets and it will "
                "continue from here."
            )
            break

    runs = load_runs(out)
    mins = (time.time() - started) / 60
    print(f"\n{len(runs)} runs now in {out} | {mins:.1f} min this session")
    print(f"router {router.stats}")


if __name__ == "__main__":
    main()
