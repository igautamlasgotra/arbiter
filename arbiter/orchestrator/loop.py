"""The refinement loop.

This is literally what the mentor described:

    one agent solves -> another tests and validates it -> a third solves it
    again using that feedback -> repeat until the solution is correct

with one necessary addition: it is bounded. "Repeat until correct" is an
infinite loop on any task the model cannot solve, so the loop also stops on
iteration / call / token / wall-clock limits, on convergence, and on repeated
identical output. Every stop is recorded with its reason.

Conditions A, B and D are the SAME loop with different settings - not three
codebases. That is what keeps the comparison honest.
"""

from __future__ import annotations

from typing import Optional

from arbiter.agents import roles
from arbiter.core.schemas import Action, Family, Task, Verdict, WorkflowSpec
from arbiter.core.state import Budget, RunState, StopReason
from arbiter.llm.router import AllKeysExhaustedError
from arbiter.orchestrator.gate import DEFAULT_TAU, GateReading, SignalGate
from arbiter.llm.router import LLMRouter
from arbiter.validators.answer_match import validate_answer
from arbiter.validators.python_exec import strip_fences, validate_code
from arbiter.validators.sql_exec import validate_sql


def validate(task: Task, content: str) -> Verdict:
    """Objective, tool-based validation. Dispatch on family."""
    if task.family is Family.CODE:
        return validate_code(task, content)
    if task.family is Family.SQL:
        return validate_sql(task, content)
    if task.family is Family.MATH:
        return validate_answer(task, content)
    return Verdict(
        passed=False,
        detail=f"no validator wired for family {task.family.value} yet",
        validator="none",
    )


def plan_static(task: Task, condition: str) -> WorkflowSpec:
    """Fixed workflows for the baseline conditions."""
    if condition == "A":  # single agent, one shot
        return WorkflowSpec(roles=["generator"], max_iterations=1, rationale="baseline A")
    if condition == "B":  # generator <-> validator loop
        return WorkflowSpec(
            roles=["generator"], validators=["tool"], max_iterations=5, rationale="baseline B"
        )
    if condition == "C":  # fixed pipeline with a critic and a separate repairer
        return WorkflowSpec(
            roles=["generator", "critic", "repair"],
            validators=["tool", "critic"],
            max_iterations=5,
            rationale="baseline C",
        )
    if condition == "E":  # signal-gated refinement
        # Same roles and the same iteration ceiling as B. The only difference
        # is what happens after a failure: B always refines, E asks the gate
        # whether refining is still worth a call. Keeping the role set and the
        # budget identical is what makes the pair a controlled comparison.
        return WorkflowSpec(
            roles=["generator"],
            validators=["tool"],
            max_iterations=5,
            rationale="signal-gated refinement",
        )
    return WorkflowSpec(roles=["generator"], validators=["tool"], max_iterations=5)


def decide(
    verdict: Verdict,
    state: RunState,
    *,
    reading: Optional[GateReading] = None,
) -> Action:
    """Decision policy. Small and inspectable on purpose.

    Two kinds of adaptation meet here, and the contrast between them is what
    conditions D and E are for:

      D escalates by *adding an agent* -- once refinement has visibly stopped
        working, bring in a differently-primed solver.
      E escalates by *abandoning the trajectory* -- if the verifier's feedback
        cannot be acted on, or acting on it has stopped changing anything,
        spend the next call on an independent attempt instead.

    `reading` is supplied only for condition E; without it the behaviour is
    exactly what it was before the gate existed.
    """
    if verdict.passed:
        return Action.ACCEPT
    if state.should_stop() is not None:
        return Action.STOP
    if reading is not None:
        return Action.REFINE if reading.refine else Action.RESAMPLE
    # two failures with no score improvement: refinement is not working,
    # bring in the repair specialist instead of asking again
    if state.stale_iterations >= 1 and "repair" not in state.spec.roles:
        return Action.ADD_AGENT
    return Action.REFINE


def run_task(
    task: Task,
    router: LLMRouter,
    *,
    condition: str = "B",
    budget: Optional[Budget] = None,
    seed: int = 0,
    adaptive: bool = False,
    tau: float = DEFAULT_TAU,
) -> RunState:
    """Execute one task under one condition. Returns the full RunState."""
    state = RunState(task=task, condition=condition, budget=budget, seed=seed)
    return run_task_with_state(
        state, router, condition=condition, adaptive=adaptive, tau=tau
    )


def run_task_with_state(
    state: RunState,
    router: LLMRouter,
    *,
    condition: str = "B",
    adaptive: bool = False,
    tau: float = DEFAULT_TAU,
) -> RunState:
    """Same loop, but on a caller-supplied state.

    The web UI needs this so it can attach a live event listener before the
    run starts. Splitting it here keeps the orchestrator unaware of the UI.
    """
    task = state.task

    if adaptive:
        from arbiter.orchestrator.planner import plan_adaptive

        state.spec = plan_adaptive(task, router, state)
    else:
        state.spec = plan_static(task, condition)
    state.budget.max_iterations = min(
        state.budget.max_iterations, state.spec.max_iterations
    )
    state.record("plan", summary=state.spec.rationale, roles=state.spec.roles)

    # The gate exists only for condition E. Every other condition runs the
    # identical loop with `gate is None`, which is what keeps E a controlled
    # variation of B rather than a second implementation.
    gate = SignalGate(tau=tau) if condition == "E" else None
    if gate is not None:
        state.record("plan", summary=f"signal gate active, tau={tau:.2f}", tau=tau)

    solution_text = ""
    resampling = False
    attempt_was_resample = False
    while True:
        reason = state.should_stop()
        if reason is not None:
            state.stop_reason = reason
            break
        state.iteration += 1

        # ---- generate ------------------------------------------------
        try:
            use_repair = "repair" in state.spec.roles and state.feedback is not None
            if use_repair:
                sol = roles.repair(task, router, state, state.feedback or "")
                actor = "repair"
            elif resampling:
                # An independent draw: no feedback, a non-zero temperature and
                # a different seed, or the provider would return the identical
                # answer and re-sampling would be a no-op. This is the same
                # move condition A+ makes, which is what lets the gate's
                # degenerate settings coincide with the two baselines.
                # The seed is offset by a large prime rather than by one.
                # Adjacent seeds are not independent draws: seeds 0 and 1
                # returned the identical answer on a maths task where seeds 2
                # and 3 both differed, so stepping the seed by one was quietly
                # turning some re-samples into repeats.
                sol = roles.generator(
                    task,
                    router,
                    state,
                    None,
                    temperature=0.7,
                    seed=state.seed * 1_000_003 + 7919 * state.resample_count,
                )
                actor = "generator"
            else:
                sol = roles.generator(task, router, state, state.feedback)
                actor = "generator"
            solution_text = strip_fences(sol.content)
        except AllKeysExhaustedError:
            # Infrastructure failure, not a result. Running out of API quota
            # says nothing about whether this condition can solve this task, so
            # it must not be written to the trace as a failed run -- it has to
            # reach the runner, which checkpoints and stops so the sweep can
            # resume. The first full sweep did the opposite: it recorded 905
            # quota failures as experimental outcomes and reported itself
            # complete in thirty seconds.
            raise
        except Exception as exc:  # malformed JSON, parse failure, etc.
            state.record("error", summary=str(exc)[:300])
            state.stop_reason = StopReason.ERROR
            break

        state.record(
            "generate",
            summary=f"{len(solution_text)} chars"
            + (" (independent sample)" if resampling else ""),
            role=actor,
            resampled=resampling,
        )
        attempt_was_resample = resampling
        resampling = False

        # ---- validate: tools first, they are ground truth -------------
        verdict = validate(task, solution_text)
        state.record(
            "validate",
            summary=f"{verdict.validator} score={verdict.score:.2f}",
            role=verdict.validator,
            passed=verdict.passed,
            score=verdict.score,
            is_objective=verdict.is_objective,
        )

        # ---- optional LLM critic, recorded but never authoritative -----
        if "critic" in state.spec.roles and not verdict.passed:
            try:
                crit = roles.critic(task, solution_text, router, state)
                cv = roles.critique_to_verdict(crit)
                state.record(
                    "validate",
                    summary=f"critic passed={cv.passed}",
                    role="llm_critic",
                    passed=cv.passed,
                    is_objective=False,
                    # false accept: critic approved something execution rejected
                    false_accept=bool(cv.passed and not verdict.passed),
                )
                if cv.detail:
                    verdict = verdict.model_copy(
                        update={"detail": f"{verdict.detail}\n\nReviewer notes:\n{cv.detail}"}
                    )
            except AllKeysExhaustedError:
                raise
            except Exception as exc:
                state.record("error", summary=f"critic failed: {exc}"[:300])

        improved = state.note_attempt(
            solution_text, verdict.score, from_refinement=not attempt_was_resample
        )
        if state.stop_reason is StopReason.CYCLE_DETECTED:
            state.record("stop", summary="identical output repeated")
            break

        # ---- gate: is refining still worth another call? --------------
        reading: Optional[GateReading] = None
        if gate is not None and not verdict.passed:
            reading = gate.measure(
                verdict,
                improved=improved,
                stale_iterations=state.stale_iterations,
                patience=state.budget.no_improvement_patience,
            )
            state.record("gate", summary=reading.summary(), **reading.as_event())

        # ---- decide ---------------------------------------------------
        action = decide(verdict, state, reading=reading)
        state.record("decide", summary=action.value)

        if action is Action.ACCEPT:
            state.stop_reason = StopReason.ACCEPTED
            state.best_score = max(state.best_score, verdict.score)
            state.best_content = solution_text
            break
        if action is Action.STOP:
            state.stop_reason = state.should_stop() or StopReason.MAX_ITERATIONS
            break
        if action is Action.ADD_AGENT:
            state.spec = state.spec.with_role("repair")
            state.record("plan", summary="added repair agent", roles=state.spec.roles)

        if action is Action.RESAMPLE:
            state.resample_count += 1
            resampling = True
            state.feedback = None
            # The patience counter measures whether a *refinement trajectory*
            # has converged. A fresh independent attempt is not part of that
            # trajectory, so the counter is reset: otherwise two unlucky draws
            # would end the run for a reason that does not apply to
            # independent sampling. Every cap that governs cost (iterations,
            # LLM calls, tokens, wall-clock) is left untouched, so condition E
            # cannot do more total work than B, C or D.
            state.stale_iterations = 0
            continue

        state.feedback = (
            f"Validation result: {verdict.detail}\n\n"
            f"Your previous attempt was:\n{solution_text}"
        )

    state.record("stop", summary=(state.stop_reason or StopReason.ERROR).value)
    return state
