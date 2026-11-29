"""Resumable experiment runner.

Resumability is not a nicety. A full sweep is thousands of calls against a
free tier; a quota error six hours in must not destroy the run. Every finished
task-run is appended to JSONL immediately and skipped on the next invocation,
so re-running the same command after the quota resets simply continues.

Usage:
    python -m arbiter.bench.runner --dataset smoke --conditions A B --seeds 0
    python -m arbiter.bench.runner --dataset smoke --conditions D --adaptive
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

from arbiter.config import TRACE_DIR, build_router
from arbiter.core.schemas import Task
from arbiter.core.state import Budget
from arbiter.llm.router import AllKeysExhaustedError, LLMRouter
from arbiter.orchestrator.baselines import run_single_budget_matched
from arbiter.orchestrator.gate import DEFAULT_TAU
from arbiter.orchestrator.loop import run_task

DATASET_DIR = Path(__file__).parent / "datasets"


def load_tasks(name: str) -> list[Task]:
    path = DATASET_DIR / f"{name}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"no dataset at {path}")
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [Task.model_validate(r) for r in rows]


def completed_keys(out: Path) -> set[tuple[str, str, int]]:
    """(task_id, condition, seed) triples already on disk and usable.

    A run that ended in `error` is not a completed task-run: it is a run that
    did not happen, usually because the provider failed. Treating it as done
    would bake an infrastructure failure into the results permanently, since
    resuming would skip over it forever. Those rows are therefore ignored here
    and retried on the next invocation.
    """
    if not out.exists():
        return set()
    done = set()
    for line in out.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue  # tolerate a torn final line from a killed run
        if r.get("stop_reason") == "error":
            continue
        done.add((r["task_id"], r["condition"], r.get("seed", 0)))
    return done



def matched_budget_for(out: Path, task_id: str, seed: int) -> int | None:
    """Token budget condition D actually used on this task, for condition A+.

    Budget matching is per-task, not a global average: an easy task that D
    solved in one iteration must not hand A+ the budget of a hard one.
    """
    for r in completed_runs(out):
        if r.get("task_id") == task_id and r.get("condition") == "D" and r.get("seed", 0) == seed:
            return int(r.get("total_tokens", 0)) or None
    return None


def completed_runs(out: Path) -> list[dict]:
    if not out.exists():
        return []
    rows = []
    for line in out.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def condition_label(condition: str, tau: float) -> str:
    """How a run is recorded, and therefore what resuming treats as done.

    An ablation run of condition E at a non-default threshold is a different
    experimental condition from E itself, so it gets its own label. Without
    this the resume logic would see the main E run on a task and skip the
    ablation point for it.
    """
    if condition == "E" and abs(tau - DEFAULT_TAU) > 1e-9:
        return f"E@{tau:.2f}"
    return condition


def run_sweep(
    tasks: Iterable[Task],
    router: LLMRouter,
    conditions: list[str],
    seeds: list[int],
    out: Path,
    adaptive: bool = False,
    budget: Budget | None = None,
    tau: float = DEFAULT_TAU,
) -> dict:
    done = completed_keys(out)
    tasks = list(tasks)
    total = len(tasks) * len(conditions) * len(seeds)
    ran = skipped = failed = 0

    for seed in seeds:
        for condition in conditions:
            label = condition_label(condition, tau)
            for task in tasks:
                key = (task.task_id, label, seed)
                if key in done:
                    skipped += 1
                    continue
                try:
                    if condition == "A+":
                        # A+ must be matched to what the adaptive condition
                        # actually spent on THIS task, so it is run after D and
                        # reads D's recorded token usage from the same file.
                        matched = matched_budget_for(out, task.task_id, seed)
                        if matched is None:
                            print(
                                f"  {task.task_id}: skipping A+ "
                                "(run condition D first so there is a budget to match)"
                            )
                            skipped += 1
                            continue
                        state = run_single_budget_matched(
                            task, router, token_budget=matched, seed=seed
                        )
                    else:
                        state = run_task(
                            task,
                            router,
                            condition=condition,
                            seed=seed,
                            adaptive=adaptive or condition == "D",
                            budget=budget.model_copy() if budget else None,
                            tau=tau,
                        )
                        state.condition = label
                except AllKeysExhaustedError as exc:
                    print(f"\n!! {exc}")
                    print(f"   progress saved to {out}; rerun this command to resume.")
                    return {"ran": ran, "skipped": skipped, "failed": failed, "halted": True}
                except Exception as exc:  # one bad task must not sink the sweep
                    failed += 1
                    print(f"  {task.task_id}/{condition}: ERROR {exc}")
                    continue

                state.append_jsonl(out)
                ran += 1
                mark = "PASS" if state.best_score >= 1.0 else "fail"
                extra = f" resamples={state.resample_count}" if state.resample_count else ""
                print(
                    f"  [{ran + skipped}/{total}] {task.task_id} {label} s{seed}: "
                    f"{mark} score={state.best_score:.2f} "
                    f"iters={state.iteration} calls={state.llm_calls} "
                    f"tok={state.tokens_used}{extra} "
                    f"stop={state.stop_reason.value if state.stop_reason else '?'}"
                )

    return {"ran": ran, "skipped": skipped, "failed": failed, "halted": False}


def main() -> None:
    ap = argparse.ArgumentParser(description="ARBITER experiment runner")
    ap.add_argument("--dataset", default="smoke")
    ap.add_argument("--conditions", nargs="+", default=["B"])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0])
    ap.add_argument("--out", default=None)
    ap.add_argument("--adaptive", action="store_true")
    ap.add_argument("--max-tokens", type=int, default=60_000)
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument(
        "--tau",
        type=float,
        default=DEFAULT_TAU,
        help="condition E threshold; non-default values are recorded as E@<tau>",
    )
    # Filters, so a long sweep can be run a family or a handful of tasks at a
    # time. They narrow what is attempted; they never change how a task runs,
    # so a sweep assembled from several filtered invocations is identical to
    # one unfiltered invocation.
    ap.add_argument("--family", nargs="+", default=None, choices=["code", "sql", "math"])
    ap.add_argument("--task", nargs="+", default=None, help="explicit task ids")
    ap.add_argument("--limit", type=int, default=None, help="first N tasks after filtering")
    args = ap.parse_args()

    out = Path(args.out) if args.out else TRACE_DIR / f"{args.dataset}.jsonl"
    router = build_router(cache_enabled=not args.no_cache)
    tasks = load_tasks(args.dataset)

    if args.family:
        tasks = [t for t in tasks if t.family.value in set(args.family)]
    if args.task:
        tasks = [t for t in tasks if t.task_id in set(args.task)]
    if args.limit is not None:
        tasks = tasks[: args.limit]
    if not tasks:
        raise SystemExit("no tasks left after filtering")

    print(
        f"dataset={args.dataset} tasks={len(tasks)} "
        f"conditions={args.conditions} seeds={args.seeds} tau={args.tau} -> {out}"
    )
    summary = run_sweep(
        tasks,
        router,
        args.conditions,
        args.seeds,
        out,
        adaptive=args.adaptive,
        budget=Budget(max_tokens=args.max_tokens),
        tau=args.tau,
    )
    print(f"\n{summary} | router {router.stats}")


if __name__ == "__main__":
    main()
