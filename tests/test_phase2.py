"""Tests for the Phase-2 additions: the SQL family, the signal gate and the
frozen ARBITER-60 benchmark. All offline - no API key, no cost.

The gate tests are the ones that matter most. Condition E is the only claim in
this project that is ours rather than the literature's, so its two degenerate
settings being equal to the two published baselines is asserted here rather
than only described in the report.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from arbiter.core.schemas import Action, Family, Task, Verdict
from arbiter.core.state import Budget, RunState
from arbiter.llm.cache import ResponseCache
from arbiter.llm.mock import MockProvider
from arbiter.llm.router import LLMRouter
from arbiter.orchestrator.gate import DEFAULT_TAU, REFINE, RESAMPLE, SignalGate
from arbiter.orchestrator.loop import decide, plan_static, run_task, validate
from arbiter.validators.answer_match import validate_answer
from arbiter.validators.python_exec import validate_code
from arbiter.validators.sql_exec import strip_sql, validate_sql

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "arbiter" / "bench" / "datasets" / "arbiter60.jsonl"
MANIFEST = ROOT / "arbiter" / "bench" / "datasets" / "arbiter60.manifest.json"
DB = "arbiter/bench/datasets/db/chinook.sqlite"


def mock_router() -> LLMRouter:
    return LLMRouter([MockProvider()], ResponseCache(enabled=False))


def sql_task(question: str, gold: str, task_id: str = "t") -> Task:
    return Task(
        task_id=task_id,
        family=Family.SQL,
        prompt=question,
        gold_sql=gold,
        db_path=DB,
    )


# --------------------------------------------------------------- SQL validator


def test_gold_query_passes_its_own_validator():
    task = sql_task("How many genres?", "SELECT COUNT(*) FROM Genre")
    verdict = validate_sql(task, "SELECT COUNT(*) FROM Genre")
    assert verdict.passed and verdict.score == 1.0
    assert verdict.is_objective


def test_fenced_query_with_prose_and_semicolon_is_accepted():
    task = sql_task("How many genres?", "SELECT COUNT(*) FROM Genre")
    noisy = "```sql\nSELECT COUNT(*) FROM Genre;\n```\nThat counts the genres."
    assert validate_sql(task, noisy).passed


def test_wrong_query_fails_with_row_counts_in_the_feedback():
    task = sql_task("How many genres?", "SELECT COUNT(*) FROM Genre")
    verdict = validate_sql(task, "SELECT Name FROM Artist")
    assert not verdict.passed
    assert verdict.evidence["rows_expected"] == 1
    assert verdict.evidence["rows_returned"] == 275
    assert "row" in verdict.detail.lower()


def test_write_attempts_are_refused_before_execution():
    task = sql_task("How many genres?", "SELECT COUNT(*) FROM Genre")
    verdict = validate_sql(task, "DELETE FROM Genre")
    assert not verdict.passed
    assert verdict.evidence["rejected"] == "not a read-only select"
    # the database must be untouched
    con = sqlite3.connect(f"file:{ROOT / DB}?mode=ro", uri=True)
    try:
        assert con.execute("SELECT COUNT(*) FROM Genre").fetchone()[0] == 25
    finally:
        con.close()


def test_syntax_error_reaches_sqlite_so_the_message_is_useful():
    """A mistyped keyword should get SQLite's error, not a statement-type
    complaint: the driver names the offending token, which is feedback the
    model can act on."""
    task = sql_task("How many genres?", "SELECT COUNT(*) FROM Genre")
    verdict = validate_sql(task, "SELCT COUNT(*) FROM Genre")
    assert not verdict.passed
    assert "syntax error" in verdict.detail.lower()
    assert verdict.evidence["localisation"] == 0.8


def test_row_order_matters_only_when_the_gold_query_asks_for_it():
    unordered = sql_task("Name the genres", "SELECT Name FROM Genre")
    reordered = "SELECT Name FROM Genre ORDER BY Name DESC"
    assert validate_sql(unordered, reordered).passed

    ordered = sql_task("Genres A-Z", "SELECT Name FROM Genre ORDER BY Name")
    verdict = validate_sql(ordered, "SELECT Name FROM Genre ORDER BY Name DESC")
    assert not verdict.passed
    assert "order" in verdict.detail.lower()


def test_runaway_query_is_aborted_rather_than_hanging():
    task = sql_task("How many genres?", "SELECT COUNT(*) FROM Genre")
    verdict = validate_sql(
        task, "SELECT COUNT(*) FROM Track a, Track b, Track c, InvoiceLine d"
    )
    assert not verdict.passed
    assert "interrupted" in verdict.detail.lower()


def test_partial_credit_is_graded_but_never_reaches_a_pass():
    """A query that returns a superset should score above zero, so the loop can
    see improvement, while still not counting as correct."""
    task = sql_task("Name the genres", "SELECT Name FROM Genre")
    verdict = validate_sql(
        task, "SELECT Name FROM Genre UNION SELECT Name FROM MediaType"
    )
    assert not verdict.passed
    assert 0.0 < verdict.score < 1.0


def test_strip_sql_drops_fences_and_trailing_commentary():
    assert strip_sql("```sql\nSELECT 1;\n```\nnotes") == "SELECT 1"
    assert strip_sql("SELECT 1") == "SELECT 1"


def test_loop_dispatches_the_sql_family():
    task = sql_task("How many genres?", "SELECT COUNT(*) FROM Genre")
    assert validate(task, "SELECT COUNT(*) FROM Genre").validator == "sql_exec"


# ------------------------------------------------------- localisation ladder


def test_the_three_validators_report_the_intended_localisation_ladder():
    """code > sql > math. This ordering is the experiment, so it is asserted."""
    code = Task(
        task_id="c",
        family=Family.CODE,
        prompt="add",
        tests="def check_1():\n    assert solve(1, 1) == 2\n",
        entry_point="solve",
    )
    code_v = validate_code(code, "def solve(a, b):\n    return a - b\n")
    sql_v = validate_sql(
        sql_task("How many genres?", "SELECT COUNT(*) FROM Genre"),
        "SELECT Name FROM Artist",
    )
    math_v = validate_answer(
        Task(task_id="m", family=Family.MATH, prompt="2+2", gold_answer="4"), "5"
    )

    assert code_v.evidence["localisation"] == 1.0
    assert sql_v.evidence["localisation"] == 0.5
    assert math_v.evidence["localisation"] == 0.0
    assert (
        code_v.evidence["localisation"]
        > sql_v.evidence["localisation"]
        > math_v.evidence["localisation"]
    )


def test_failing_code_names_which_check_failed():
    """Localisation 1.0 has to mean something concrete: the name is in the text."""
    code = Task(
        task_id="c",
        family=Family.CODE,
        prompt="add",
        tests=(
            "def check_adds():\n    assert solve(1, 1) == 2\n\n"
            "def check_zero():\n    assert solve(0, 0) == 0\n"
        ),
        entry_point="solve",
    )
    verdict = validate_code(code, "def solve(a, b):\n    return a - b\n")
    assert "check_adds" in verdict.detail
    assert verdict.evidence["failed"] == ["check_adds"]
    assert verdict.score == 0.5  # check_zero still passes: graded, not binary


def test_a_solution_named_like_a_test_is_not_counted_as_one():
    """Regression: a benchmark function called check_occurences was collected as
    a fourth test case, called with no arguments, and capped a correct solution
    at 0.75 purely because of its name."""
    task = Task(
        task_id="c",
        family=Family.CODE,
        prompt="n/a",
        tests=(
            "def check_1():\n    assert check_occurences([1, 2]) == 2\n\n"
            "def check_2():\n    assert check_occurences([]) == 0\n"
        ),
        entry_point="check_occurences",
    )
    verdict = validate_code(task, "def check_occurences(xs):\n    return len(xs)\n")
    assert verdict.passed
    assert verdict.evidence["tests_total"] == 2
    assert verdict.score == 1.0


# ------------------------------------------------------------------ the gate


def verdict_with(localisation: float, detail: str = "nope", score: float = 0.0) -> Verdict:
    return Verdict(
        passed=False,
        score=score,
        detail=detail,
        validator="test",
        is_objective=True,
        evidence={"localisation": localisation},
    )


def test_informativeness_is_localisation_times_recency():
    gate = SignalGate()
    reading = gate.measure(
        verdict_with(0.5), improved=True, stale_iterations=0, patience=2
    )
    assert reading.localisation == 0.5
    assert reading.recency == 1.0
    assert reading.informativeness == 0.5


def test_an_unlocalised_verdict_resamples_immediately():
    """The maths case. The verifier can only say 'wrong', so refining has
    nothing to act on and the budget goes to an independent attempt."""
    gate = SignalGate()
    reading = gate.measure(
        verdict_with(0.0), improved=False, stale_iterations=0, patience=2
    )
    assert reading.informativeness == 0.0
    assert reading.decision == RESAMPLE


def test_a_localised_verdict_refines_on_the_first_failure():
    """The code case: executed tests name the failing check, so refine."""
    gate = SignalGate()
    reading = gate.measure(
        verdict_with(1.0), improved=False, stale_iterations=0, patience=2
    )
    assert reading.decision == REFINE


def test_strong_localisation_cannot_keep_a_stalled_trajectory_alive():
    """The reason informativeness multiplies rather than adds. Identical
    feedback twice with no score movement means the loop is repeating a move
    that already failed, which is MAST's step-repetition failure; it must
    resample even though the verifier is as localised as it gets."""
    gate = SignalGate()
    first = gate.measure(
        verdict_with(1.0, detail="same"), improved=False, stale_iterations=0, patience=2
    )
    assert first.decision == REFINE  # novel feedback the first time

    second = gate.measure(
        verdict_with(1.0, detail="same"), improved=False, stale_iterations=2, patience=2
    )
    assert second.novelty == 0.0
    assert second.movement == 0.0
    assert second.informativeness == 0.0
    assert second.decision == RESAMPLE


def test_novel_feedback_keeps_a_localised_trajectory_going():
    gate = SignalGate()
    gate.measure(
        verdict_with(1.0, detail="first"), improved=False, stale_iterations=0, patience=2
    )
    reading = gate.measure(
        verdict_with(1.0, detail="second"),
        improved=False,
        stale_iterations=2,
        patience=2,
    )
    assert reading.novelty == 1.0
    assert reading.decision == REFINE


def test_tau_zero_always_refines_which_is_condition_B():
    """First degenerate endpoint. With tau = 0 the gate never declines to
    refine, so condition E reduces exactly to the generator/validator loop."""
    gate = SignalGate(tau=0.0)
    for localisation in (0.0, 0.5, 1.0):
        reading = gate.measure(
            verdict_with(localisation, detail=f"d{localisation}"),
            improved=False,
            stale_iterations=2,
            patience=2,
        )
        assert reading.decision == REFINE


def test_tau_above_one_never_refines_which_is_condition_A_plus():
    """Second degenerate endpoint. Informativeness is bounded above by 1.0, so
    any tau above it makes every decision a re-sample: independent sampling,
    which is what the budget-matched single agent does."""
    gate = SignalGate(tau=1.01)
    for localisation in (0.0, 0.5, 1.0):
        reading = gate.measure(
            verdict_with(localisation, detail=f"d{localisation}"),
            improved=True,
            stale_iterations=0,
            patience=2,
        )
        assert reading.decision == RESAMPLE


def test_an_llm_critic_verdict_never_counts_as_localised():
    """Huang et al.'s point, enforced in code: an unreliable opinion is not
    feedback that can be acted on, whatever it claims about itself."""
    gate = SignalGate()
    advisory = Verdict(
        passed=False,
        detail="looks wrong to me",
        validator="llm_critic",
        is_objective=False,
        evidence={"localisation": 1.0},
    )
    reading = gate.measure(advisory, improved=True, stale_iterations=0, patience=2)
    assert reading.localisation == 0.0
    assert reading.decision == RESAMPLE


def test_a_validator_that_declares_no_localisation_is_treated_as_unlocalised():
    """A new validator must not be able to inflate the gate by omission."""
    gate = SignalGate()
    silent = Verdict(passed=False, detail="x", validator="new", is_objective=True)
    assert gate.measure(
        silent, improved=True, stale_iterations=0, patience=2
    ).localisation == 0.0


def test_decide_returns_resample_only_when_the_gate_says_so():
    task = Task(task_id="t", family=Family.MATH, prompt="p", gold_answer="1")
    state = RunState(task=task, condition="E", budget=Budget())
    state.spec = plan_static(task, "E")

    gate = SignalGate()
    reading = gate.measure(
        verdict_with(0.0), improved=False, stale_iterations=0, patience=2
    )
    assert decide(verdict_with(0.0), state, reading=reading) is Action.RESAMPLE

    # with no reading the pre-existing behaviour is untouched
    assert decide(verdict_with(0.0), state) is Action.REFINE


# ------------------------------------------------- condition E through the loop


def test_condition_E_matches_B_in_roles_and_budget():
    """E must differ from B only in what it does after a failure, or the
    comparison between them is not controlled."""
    task = Task(task_id="t", family=Family.CODE, prompt="p")
    b, e = plan_static(task, "B"), plan_static(task, "E")
    assert b.roles == e.roles
    assert b.max_iterations == e.max_iterations
    assert b.validators == e.validators


def test_condition_E_refines_on_code_and_records_the_gate():
    """The mock provider is wrong first and right once it sees feedback, so a
    refining condition solves the task. Code is localised, so E should refine."""
    task = Task(
        task_id="code-e",
        family=Family.CODE,
        prompt="Write a function to double x",
        # solve(3) and not solve(2): the mock's deliberately wrong answer is
        # "x + 2", which coincides with doubling at x == 2 and would pass on
        # the first attempt, leaving the gate with nothing to decide.
        tests="def check_1():\n    assert solve(3) == 6\n",
        entry_point="solve",
    )
    state = run_task(task, mock_router(), condition="E")

    assert state.best_score == 1.0
    assert state.resample_count == 0
    gates = [e for e in state.trace if e.kind == "gate"]
    assert gates, "a gate decision should be recorded on every failed iteration"
    assert gates[0].data["decision"] == REFINE
    assert gates[0].data["localisation"] == 1.0


def test_condition_E_resamples_on_maths_where_feedback_is_unlocalised():
    task = Task(
        task_id="math-e",
        family=Family.MATH,
        prompt="What is 2 plus 2?",
        gold_answer="4",
    )
    state = run_task(task, mock_router(), condition="E")

    gates = [e for e in state.trace if e.kind == "gate"]
    assert gates
    assert gates[0].data["decision"] == RESAMPLE
    assert gates[0].data["localisation"] == 0.0
    assert state.resample_count >= 1
    # the re-sample must be an independent draw, not a disguised refinement
    resampled = [
        e for e in state.trace if e.kind == "generate" and e.data.get("resampled")
    ]
    assert resampled


def test_resampling_resets_patience_but_not_the_cost_caps():
    """E is allowed to escape a stalled trajectory, but never to do more total
    work than B, C or D: the caps that cost money are untouched."""
    task = Task(
        task_id="math-cap",
        family=Family.MATH,
        prompt="What is 2 plus 2?",
        gold_answer="4",
    )
    budget = Budget(max_iterations=4)
    state = run_task(task, mock_router(), condition="E", budget=budget)
    assert state.iteration <= 4
    assert state.llm_calls <= budget.max_llm_calls


def test_other_conditions_record_no_gate_events():
    task = Task(
        task_id="code-b",
        family=Family.CODE,
        prompt="Write a function to double x",
        tests="def check_1():\n    assert solve(2) == 4\n",
        entry_point="solve",
    )
    for condition in ("A", "B", "C"):
        state = run_task(task, mock_router(), condition=condition)
        assert not [e for e in state.trace if e.kind == "gate"]
        assert state.resample_count == 0


def test_resamples_appear_in_the_flat_record():
    task = Task(
        task_id="math-rec",
        family=Family.MATH,
        prompt="What is 2 plus 2?",
        gold_answer="4",
    )
    record = run_task(task, mock_router(), condition="E").to_record()
    assert "resamples" in record
    assert record["resamples"] >= 1


# ------------------------------------------------------- the frozen benchmark


@pytest.mark.skipif(not DATASET.exists(), reason="benchmark not built")
def test_benchmark_digest_matches_its_manifest():
    """The benchmark is frozen. If this fails, the dataset changed and every
    number already computed from it is stale."""
    payload = DATASET.read_text(encoding="utf-8").rstrip("\n")
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert digest == manifest["sha256"]
    assert manifest["n_tasks"] == 60


@pytest.mark.skipif(not DATASET.exists(), reason="benchmark not built")
def test_benchmark_is_balanced_across_families_and_strata():
    tasks = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(tasks) == 60
    for family in ("code", "sql", "math"):
        rows = [t for t in tasks if t["family"] == family]
        assert len(rows) == 20, family
        strata = {s: sum(1 for t in rows if t["meta"]["stratum"] == s) for s in
                  ("easy", "medium", "hard")}
        assert strata == {"easy": 7, "medium": 7, "hard": 6}, (family, strata)


@pytest.mark.skipif(not DATASET.exists(), reason="benchmark not built")
def test_every_benchmark_task_validates_against_its_own_reference():
    """The gold answer of every task must satisfy that task's validator. A
    benchmark whose own answers fail is measuring the benchmark, not the system
    -- which is exactly the defect that produced a task scoring 0.75 under all
    five conditions earlier in this project."""
    tasks = [
        Task.model_validate(json.loads(line))
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    failures = []
    for task in tasks:
        if task.family is Family.SQL:
            reference = task.gold_sql or ""
        elif task.family is Family.MATH:
            reference = task.gold_answer or ""
        else:
            continue  # code references live in the source dataset, not the task
        if not validate(task, reference).passed:
            failures.append(task.task_id)
    assert not failures, f"tasks failing their own gold answer: {failures}"


@pytest.mark.skipif(not DATASET.exists(), reason="benchmark not built")
def test_difficulty_labels_come_from_the_reference_not_from_performance():
    """Guards the non-circularity of the stratification: the signal must be a
    property of the task, never of a measured run."""
    tasks = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    allowed = {
        "ast_nodes_in_reference_solution",
        "spider_component_count_of_gold_query",
        "calculator_steps_in_reference_solution",
    }
    for task in tasks:
        assert task["meta"]["difficulty_signal"] in allowed
        # A bare SELECT scores zero components, which is a legitimate value for
        # the easy stratum, so the requirement is that the signal is recorded
        # and numeric -- not that it is positive.
        assert isinstance(task["meta"]["difficulty_value"], (int, float))
        assert task["meta"]["difficulty_value"] >= 0


# --------------------------------------------- provider failure classification
#
# The two defects tested below cost a complete sweep: 905 of 996 rows in the
# first run of the full benchmark were quota failures recorded as experimental
# results. Both are regression-tested rather than only fixed.


def quota_429(kind: str) -> str:
    """A realistic Gemini 429 body for a per-minute or per-day violation."""
    quota_id = {
        "minute": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier",
        "day": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
    }[kind]
    return json.dumps(
        {
            "error": {
                "code": 429,
                "message": "Quota exceeded for quota metric 'Generate requests'",
                "details": [
                    {"violations": [{"quotaId": quota_id}]},
                    {
                        "@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": "27s",
                    },
                ],
            }
        }
    )


def test_a_per_minute_limit_is_not_mistaken_for_a_spent_daily_quota():
    """The original check searched the body for the word 'quota', which appears
    in the per-minute message too, so the first rate limit retired the only
    key for the whole day."""
    from arbiter.llm.gemini import _classify_429

    kind, retry_after, note = _classify_429(quota_429("minute"))
    assert kind == "rate"
    assert retry_after == 27.0
    assert "PerMinute" in note


def test_a_real_daily_limit_is_still_recognised():
    from arbiter.llm.gemini import _classify_429

    kind, _, note = _classify_429(quota_429("day"))
    assert kind == "daily"
    assert "PerDay" in note


def test_an_unattributed_429_is_treated_as_retryable():
    """Waiting on a live key costs seconds; retiring one costs the sweep. When
    the body does not say which limit was hit, assume the cheap mistake."""
    from arbiter.llm.gemini import _classify_429

    assert _classify_429('{"error":{"code":429,"message":"slow down"}}')[0] == "rate"
    assert _classify_429("not json at all")[0] == "rate"


def test_quota_exhaustion_propagates_instead_of_becoming_a_failed_run():
    """A run that could not happen must not be recorded as a run that failed."""
    from arbiter.llm.base import QuotaExhaustedError
    from arbiter.llm.router import AllKeysExhaustedError

    class Dead:
        name, model, label = "dead", "d1", "dead"

        def generate(self, *a, **k):
            raise QuotaExhaustedError("daily quota exhausted")

    router = LLMRouter([Dead()], ResponseCache(enabled=False))
    task = Task(
        task_id="t",
        family=Family.CODE,
        prompt="p",
        tests="def check_1():\n    assert solve() == 1\n",
        entry_point="solve",
    )
    with pytest.raises(AllKeysExhaustedError):
        run_task(task, router, condition="B")


def test_the_planner_does_not_silently_fall_back_when_quota_is_gone():
    """Condition D without its planner is not condition D. Falling back here
    would have measured the adaptive condition with its adaptation removed."""
    from arbiter.llm.base import QuotaExhaustedError
    from arbiter.llm.router import AllKeysExhaustedError

    class Dead:
        name, model, label = "dead", "d1", "dead"

        def generate(self, *a, **k):
            raise QuotaExhaustedError("daily quota exhausted")

    router = LLMRouter([Dead()], ResponseCache(enabled=False))
    task = Task(task_id="t", family=Family.MATH, prompt="p", gold_answer="1")
    with pytest.raises(AllKeysExhaustedError):
        run_task(task, router, condition="D", adaptive=True)


def test_a_malformed_plan_still_falls_back(tmp_path):
    """The fallback must survive the fix: bad JSON from the planner is a
    different problem from having no quota, and should not sink the run."""

    class Garbage:
        name, model, label = "garbage", "g1", "garbage"

        def generate(self, prompt, *, schema=None, **k):
            from arbiter.llm.base import LLMResponse, Usage

            text = "{not valid json" if schema and "roles" in schema.get(
                "properties", {}
            ) else json.dumps({"content": "4", "reasoning": ""})
            return LLMResponse(text=text, usage=Usage(prompt_tokens=1, completion_tokens=1), provider="garbage")

    router = LLMRouter([Garbage()], ResponseCache(enabled=False))
    task = Task(task_id="t", family=Family.MATH, prompt="2+2", gold_answer="4")
    state = run_task(task, router, condition="D", adaptive=True)
    assert state.best_score == 1.0
    assert any("planner fell back" in (e.summary or "") for e in state.trace)


def test_error_runs_are_not_counted_as_completed(tmp_path):
    """Otherwise resuming a sweep skips them forever and the infrastructure
    failure becomes permanent."""
    from arbiter.bench.runner import completed_keys

    trace = tmp_path / "t.jsonl"
    trace.write_text(
        json.dumps({"task_id": "a", "condition": "B", "seed": 0, "stop_reason": "accepted"})
        + "\n"
        + json.dumps({"task_id": "b", "condition": "B", "seed": 0, "stop_reason": "error"})
        + "\n",
        encoding="utf-8",
    )
    done = completed_keys(trace)
    assert ("a", "B", 0) in done
    assert ("b", "B", 0) not in done


def test_the_router_paces_itself_when_asked():
    import time as _time

    from arbiter.llm.base import LLMResponse, Usage

    class Fast:
        name, model, label = "fast", "f1", "fast"

        def generate(self, *a, **k):
            return LLMResponse(text="{}", usage=Usage(prompt_tokens=1, completion_tokens=1), provider="fast")

    router = LLMRouter(
        [Fast()], ResponseCache(enabled=False), min_interval_seconds=0.25
    )
    started = _time.monotonic()
    for i in range(3):
        router.call(f"prompt {i}")
    assert _time.monotonic() - started >= 0.5


# ------------------------------------------------------------- the exact test


def test_our_exact_binomial_matches_scipy():
    """McNemar's exact test is a binomial test on the discordant pairs at
    p = 0.5, which `math.comb` computes in a few lines. We implement it rather
    than import SciPy, because the results page is served by the same
    serverless function that runs the orchestrator and pulling a numerical
    stack in there to run one binomial test would be a poor trade. This test
    pins the implementation against SciPy, which is available in development.
    """
    scipy_stats = pytest.importorskip("scipy.stats")
    from arbiter.bench.stats import exact_binomial_two_sided

    for n in range(1, 41):
        for b in range(n + 1):
            theirs = float(
                scipy_stats.binomtest(b, n, 0.5, alternative="two-sided").pvalue
            )
            assert exact_binomial_two_sided(b, n) == pytest.approx(theirs, abs=1e-12)


def test_mcnemar_counts_only_discordant_pairs():
    """Pairs both conditions solved, or both failed, carry no information about
    a difference. That is the whole point of pairing."""
    from arbiter.bench.stats import mcnemar

    a = {("t1", 0): True, ("t2", 0): True, ("t3", 0): False, ("t4", 0): True}
    b = {("t1", 0): True, ("t2", 0): False, ("t3", 0): False, ("t4", 0): False}
    r = mcnemar(a, b)
    assert r["n_pairs"] == 4
    assert r["only_first"] == 2  # t2 and t4
    assert r["only_second"] == 0
    assert r["discordant"] == 2
    assert r["p_value"] == pytest.approx(0.5)


def test_wilson_interval_brackets_the_estimate_and_stays_in_range():
    from arbiter.bench.stats import wilson

    for n in (1, 5, 20, 180):
        for k in (0, 1, n // 2, n):
            lo, hi = wilson(k, n)
            assert 0.0 <= lo <= hi <= 1.0
            # the interval need not be centred on k/n, but must contain it
            # except for floating-point slack at the extremes
            assert lo - 1e-9 <= k / n <= hi + 1e-9


def test_holm_is_monotone_and_never_reduces_a_p_value():
    from arbiter.bench.stats import holm

    raw = {"a": 0.01, "b": 0.04, "c": 0.03, "d": None}
    adj = holm(raw)
    assert adj["d"] is None
    for key in ("a", "b", "c"):
        assert adj[key] >= raw[key]
    assert adj["a"] <= adj["c"] <= adj["b"]
