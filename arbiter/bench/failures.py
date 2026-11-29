"""Classify failed runs against the MAST taxonomy.

Cemri et al. (2025) built MAST by annotating multi-agent traces by hand and
grouping what went wrong. What follows is a *rule-based approximation* of that
annotation, applied to our own traces, and the distinction matters enough to
state twice: these labels are assigned by pattern-matching on the recorded stop
reason and trace shape, not by a human reading each run. They are reported as
an indication of where failures concentrate, not as a validated annotation, and
the report says so.

Only the MAST categories our traces can actually evidence are used. Several of
the taxonomy's modes concern inter-agent conversation -- conversation reset,
information withholding, task derailment -- and ARBITER has no agent-to-agent
conversation at all: agents never talk to one another, they talk to the
orchestrator. Those categories are therefore structurally impossible here
rather than absent by luck, which is itself worth reporting.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

from arbiter.bench.metrics import _is_mock

# label -> (MAST category, what the rule looks for)
RULES: dict[str, tuple[str, str]] = {
    "incorrect_verification": (
        "Task verification",
        "the language-model critic accepted a solution execution rejected",
    ),
    "step_repetition": (
        "Specification",
        "the loop produced an output identical to one it had already produced",
    ),
    "no_termination_within_budget": (
        "Specification",
        "the iteration ceiling was reached without converging",
    ),
    "premature_termination": (
        "Task verification",
        "the run stopped on no-improvement while holding a partial score",
    ),
    "gave_up_at_zero": (
        "Task verification",
        "the run stopped on no-improvement having never scored above zero",
    ),
    "resource_exhaustion": (
        "Specification",
        "a token, call or wall-clock cap stopped the run",
    ),
    "malformed_output": (
        "Specification",
        "the candidate could not be executed or parsed at all",
    ),
    "unclassified": ("--", "a failure the rules above do not cover"),
}


def classify(run: dict[str, Any]) -> str:
    """One label per failed run. Order matters: the first match wins."""
    if run.get("passed"):
        return "solved"

    stop = run.get("stop_reason")
    events = run.get("trace", [])

    # A critic accepting what execution rejected is the most specific thing a
    # trace can show, so it is tested before anything about how the run ended.
    if any(e.get("data", {}).get("false_accept") for e in events):
        return "incorrect_verification"

    if stop == "cycle_detected":
        return "step_repetition"
    if stop == "max_iterations":
        return "no_termination_within_budget"
    if stop in ("max_tokens", "max_llm_calls", "max_wall_seconds"):
        return "resource_exhaustion"

    if stop == "no_improvement":
        return (
            "premature_termination"
            if (run.get("best_score") or 0) > 0
            else "gave_up_at_zero"
        )

    # Never produced anything the validator could run.
    for e in events:
        if e.get("kind") != "validate":
            continue
        detail = (e.get("summary") or "").lower()
        if "failed to run" in detail or "could not" in detail:
            return "malformed_output"
    if (run.get("best_score") or 0) <= 0.0 and stop == "accepted":
        return "unclassified"

    return "unclassified"


def distribution(
    runs: Iterable[dict[str, Any]], *, condition: str | None = None
) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for r in runs:
        if _is_mock(r):
            continue
        if condition is not None and r.get("condition") != condition:
            continue
        label = classify(r)
        if label != "solved":
            counts[label] += 1
    return dict(counts.most_common())


def by_condition(runs: Iterable[dict[str, Any]]) -> dict[str, dict[str, int]]:
    runs = [r for r in runs if not _is_mock(r)]
    conditions = sorted({r.get("condition", "?") for r in runs})
    return {c: distribution(runs, condition=c) for c in conditions}


def main() -> None:
    import argparse

    from arbiter.bench.metrics import load_runs

    ap = argparse.ArgumentParser(description="MAST-style failure classification")
    ap.add_argument("trace", nargs="?", default="traces/arbiter60.jsonl")
    args = ap.parse_args()

    runs = [r for r in load_runs(args.trace) if not _is_mock(r)]
    overall = distribution(runs)
    total = sum(overall.values())
    print(f"{len(runs)} runs, {total} failures\n")
    print("| Failure mode | MAST category | n | Share |")
    print("|---|---|---|---|")
    for label, n in overall.items():
        category = RULES.get(label, ("--", ""))[0]
        print(f"| {label} | {category} | {n} | {n/total:.0%} |" if total else "")


if __name__ == "__main__":
    main()
