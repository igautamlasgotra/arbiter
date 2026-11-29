"""Execution-based validator for the SQL family.

The point of this family is that its verifier sits between the other two in
strength, which is what makes the three-family comparison a gradient rather
than two extremes:

    code  executed unit tests   says *which* named check failed
    sql   executed query        says the result set is wrong, and how it differs
    math  answer match          says only "wrong"

So this validator deliberately stops short of diagnosing the query. It runs the
candidate and the gold query against the same database and compares the rows
that come back. It can report that eleven rows were expected and three arrived,
or that the column count is wrong, and it can show a few rows that differ --
but it cannot say which clause caused it. That is the medium rung on the
localisation ladder the refinement loop is being measured against.

Correctness follows Spider's execution-accuracy convention (Yu et al., 2018):
row order is only significant when the gold query asks for an order. A query
that happens to return the right rows in a different order is counted correct
unless ORDER BY was requested, because SQL does not promise an order otherwise.
"""

from __future__ import annotations

import re
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any, Optional

from arbiter.core.schemas import Task, Verdict

# Number of SQLite virtual-machine instructions a query may execute before it
# is aborted. A model will occasionally write an unbounded cross join over
# Track x InvoiceLine x PlaylistTrack, which is not an error -- it simply never
# finishes -- so the limit is on work done, not on wall-clock time, and is
# therefore deterministic across machines.
VM_STEP_LIMIT = 5_000_000
MAX_ROWS = 10_000
FLOAT_PLACES = 6

_FENCE = re.compile(r"```(?:sql)?\s*\n(.*?)```", re.DOTALL)
_ORDER_BY = re.compile(r"\bORDER\s+BY\b", re.IGNORECASE)
_FORBIDDEN = re.compile(
    r"\b(?:INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM)\b",
    re.IGNORECASE,
)


def strip_sql(text: str) -> str:
    """Models fence SQL, append semicolons and add prose. Take the query."""
    match = _FENCE.search(text)
    body = (match.group(1) if match else text).strip()
    # a trailing semicolon is fine, but anything after it is commentary
    if ";" in body:
        body = body.split(";", 1)[0]
    return body.strip()


def resolve_db(db_path: str) -> Path:
    """Task database paths are recorded relative to the repository root."""
    candidate = Path(db_path)
    if candidate.is_absolute():
        return candidate
    root = Path(__file__).resolve().parent.parent.parent
    return root / candidate


class _Aborted(Exception):
    pass


def _run(db: Path, query: str) -> list[tuple]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    steps = {"n": 0}

    def guard() -> int:
        steps["n"] += 1
        return 1 if steps["n"] * 1000 > VM_STEP_LIMIT else 0

    try:
        con.set_progress_handler(guard, 1000)
        cur = con.execute(query)
        return cur.fetchmany(MAX_ROWS)
    finally:
        con.set_progress_handler(None, 0)
        con.close()


def _canonical(rows: list[tuple]) -> list[tuple]:
    """Make rows comparable: round floats, render everything as a value tuple."""
    out = []
    for row in rows:
        out.append(
            tuple(
                round(v, FLOAT_PLACES) if isinstance(v, float) else v for v in row
            )
        )
    return out


def _describe_difference(got: list[tuple], want: list[tuple], ordered: bool) -> str:
    """Feedback text. Specific about the result set, silent about the query."""
    lines = []
    if got and want and len(got[0]) != len(want[0]):
        lines.append(
            f"The query returned {len(got[0])} column(s); "
            f"{len(want[0])} were expected."
        )
    if len(got) != len(want):
        lines.append(
            f"The query returned {len(got)} row(s); {len(want)} were expected."
        )

    if ordered and len(got) == len(want) and Counter(got) == Counter(want):
        lines.append(
            "The correct rows were returned but in the wrong order, and this "
            "question asks for a specific ordering."
        )
    else:
        missing = list((Counter(want) - Counter(got)).elements())[:3]
        extra = list((Counter(got) - Counter(want)).elements())[:3]
        if missing:
            lines.append(f"Rows that were expected but missing, e.g. {missing}.")
        if extra:
            lines.append(f"Rows that were returned but not expected, e.g. {extra}.")

    if not lines:
        lines.append("The result set does not match the expected result set.")
    lines.append(
        "Re-read the question against the schema and correct the query. "
        "The result set is the only feedback available here."
    )
    return "\n".join(lines)


def validate_sql(task: Task, solution: str) -> Verdict:
    if not task.gold_sql or not task.db_path:
        return Verdict(
            passed=False,
            detail="task has no gold query or database attached",
            validator="sql_exec",
            evidence={"error": "missing gold_sql or db_path", "localisation": 0.0},
        )

    db = resolve_db(task.db_path)
    if not db.exists():
        return Verdict(
            passed=False,
            detail=f"database not found at {task.db_path}",
            validator="sql_exec",
            evidence={"error": "missing database", "localisation": 0.0},
        )

    query = strip_sql(solution)
    if not query:
        return Verdict(
            passed=False,
            detail="No SQL query was produced. Return a single SELECT statement.",
            validator="sql_exec",
            evidence={"localisation": 0.0},
        )

    # The connection is opened read-only, so a write cannot succeed in any
    # case. This check exists to name the problem rather than let the driver
    # report "attempt to write a readonly database", which tells the model
    # nothing about what it did wrong.
    #
    # It deliberately does not also require the query to *start* with SELECT.
    # A mistyped keyword -- "SELCT Name FROM Genre" -- is a syntax error, and
    # SQLite's own message points at the offending token, which is far more
    # useful feedback than a complaint about the statement type.
    if _FORBIDDEN.search(query):
        return Verdict(
            passed=False,
            detail=(
                "Only a read-only query is accepted here: return a single "
                "SELECT (optionally with a WITH clause) that reads the data "
                "without modifying it."
            ),
            validator="sql_exec",
            evidence={"rejected": "not a read-only select", "localisation": 0.0},
        )

    try:
        want = _canonical(_run(db, task.gold_sql))
    except sqlite3.Error as exc:  # pragma: no cover - the benchmark verifies gold
        return Verdict(
            passed=False,
            detail=f"the gold query failed, which is a benchmark defect: {exc}",
            validator="sql_exec",
            evidence={"error": "gold query failed", "localisation": 0.0},
        )

    try:
        got = _canonical(_run(db, query))
    except sqlite3.Error as exc:
        message = str(exc)
        return Verdict(
            passed=False,
            score=0.0,
            detail=f"The query failed to execute.\n\n{message}",
            validator="sql_exec",
            # A database error names the offending token, so this is the one
            # case where SQL feedback is as localised as a failing unit test.
            evidence={"sqlite_error": message, "localisation": 0.8},
        )

    ordered = bool(_ORDER_BY.search(task.gold_sql))
    if ordered:
        correct = got == want
    else:
        correct = Counter(got) == Counter(want)

    if correct:
        return Verdict(
            passed=True,
            score=1.0,
            detail=f"The query returned the expected {len(want)} row(s).",
            validator="sql_exec",
            is_objective=True,
            evidence={
                "rows_returned": len(got),
                "rows_expected": len(want),
                "order_significant": ordered,
                "localisation": 1.0,
            },
        )

    # Graded score, so the loop can tell "nearly right" from "nothing like it".
    # Overlap of the returned row multiset with the expected one: a query that
    # drops a filter and returns a superset scores above one that errors or
    # returns the wrong columns entirely. The pass criterion stays exact.
    overlap = sum((Counter(got) & Counter(want)).values())
    union = max(len(got), len(want), 1)
    score = round(min(overlap / union, 0.99), 4)

    return Verdict(
        passed=False,
        score=score,
        detail=_describe_difference(got, want, ordered),
        validator="sql_exec",
        is_objective=True,
        evidence={
            "rows_returned": len(got),
            "rows_expected": len(want),
            "rows_matching": overlap,
            "order_significant": ordered,
            # Row counts and a sample of differing rows locate the disagreement
            # in the output but never in the query, which is the whole reason
            # this family sits between code and maths.
            "localisation": 0.5,
        },
    )
