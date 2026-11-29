"""Remove rows from a trace that are not experimental results.

A trace file is append-only during a sweep, which is what makes the sweep
resumable, but it also means a bad run is permanent until something takes it
out. Two kinds of row have to be removable:

  errors      a run that failed for an infrastructure reason -- no API quota,
              a provider timeout -- says nothing about whether the condition
              can solve the task. Leaving it in would report a billing problem
              as a scientific result.

  stale       a run made before a change to the condition it measures. When
              the behaviour of a condition changes, its old rows measure
              something that no longer exists and must not be averaged with
              the new ones.

Both need a reason recorded, so this writes a `.removed.jsonl` beside the
trace containing every row it took out. Nothing is destroyed silently.

    python tools/clean_trace.py traces/arbiter60.jsonl --errors
    python tools/clean_trace.py traces/arbiter60.jsonl --errors --conditions E E@0.70
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(description="drop non-result rows from a trace")
    ap.add_argument("trace")
    ap.add_argument(
        "--errors", action="store_true", help="drop runs whose stop_reason is error"
    )
    ap.add_argument(
        "--quota",
        action="store_true",
        help="drop runs whose trace mentions quota exhaustion, even if they "
        "ended for another reason",
    )
    ap.add_argument(
        "--conditions",
        nargs="+",
        default=[],
        help="drop every run of these conditions (for stale rows)",
    )
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    path = Path(args.trace)
    if not path.exists():
        raise SystemExit(f"no trace at {path}")

    drop_conditions = set(args.conditions)
    kept: list[str] = []
    removed: list[tuple[str, dict]] = []

    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            removed.append(("unparseable", {}))
            continue

        reason = None
        if args.errors and row.get("stop_reason") == "error":
            reason = "error"
        elif row.get("condition") in drop_conditions:
            reason = "stale condition"
        elif args.quota:
            for event in row.get("trace", []):
                text = (event.get("summary") or "").lower()
                if "quota" in text or "exhaust" in text:
                    reason = "quota"
                    break

        if reason:
            removed.append((reason, row))
        else:
            kept.append(line)

    counts = Counter(r for r, _ in removed)
    print(f"{path}: {len(kept) + len(removed)} rows read")
    for reason, n in sorted(counts.items()):
        print(f"  drop {n:5d}  {reason}")
    print(f"  keep {len(kept):5d}")

    if args.dry_run:
        print("\ndry run, nothing written")
        return
    if not removed:
        print("\nnothing to remove")
        return

    audit = path.with_suffix(".removed.jsonl")
    with audit.open("a", encoding="utf-8") as fh:
        for reason, row in removed:
            if row:
                fh.write(
                    json.dumps({"removed_because": reason, **row}, ensure_ascii=False)
                    + "\n"
                )
    path.write_text(("\n".join(kept) + "\n") if kept else "", encoding="utf-8")
    print(f"\nremoved rows appended to {audit.name}")
    print(f"{path.name} now holds {len(kept)} rows")


if __name__ == "__main__":
    main()
