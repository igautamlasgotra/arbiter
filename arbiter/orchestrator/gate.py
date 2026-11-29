"""Signal-gated refinement - condition E.

This is the one mechanism in ARBITER that is ours rather than the literature's,
so it is worth stating exactly what it is and why it should exist.

Two established results point in opposite directions. Huang et al. (ICLR 2024)
found that iterative self-correction without external feedback does not improve
results and often degrades them, which says the verifier -- not the critic -- is
the active ingredient in refinement. Tran and Kiela (2025) found that once the
token budget is held equal, a single agent sampled repeatedly matches or beats
multi-agent systems on reasoning tasks, which says the extra machinery is often
buying nothing.

Neither paper states the policy they jointly imply:

    refine while the verifier's feedback is actually informative;
    re-sample when it is not.

Conditions B and C refine unconditionally. Condition A+ re-samples
unconditionally. Neither looks at what the verifier just said. Condition E does,
and decides per iteration.

The measure
-----------
Informativeness is the product of two things, both read from what already
happened rather than from the family label:

    localisation   can the feedback be acted on? Does it say *which* unit
                   failed? Executed unit tests name the failing check and show
                   its traceback (1.0). A SQL result-set mismatch says the rows
                   are wrong and how they differ, but nothing about the query
                   (0.5). An answer match says only "wrong" (0.0).

    recency        is acting on it still changing anything? Either the score
                   moved, or the feedback itself is new. If neither is true the
                   loop is repeating a move that has already failed, which is
                   the most common multi-agent failure mode in MAST (step
                   repetition, 17.1%).

                   recency = max(movement, novelty)

    I = localisation * recency

The product matters. A sum would let strong localisation alone keep a stalled
trajectory alive, which is precisely the failure we want to escape; and it
would let novel-but-unactionable feedback -- a different wrong number every
time -- look informative. Refinement needs feedback that can be acted on *and*
evidence that acting on it is still doing something. Lose either and the
remaining budget is better spent on an independent attempt.

Why the threshold is honest
---------------------------
The policy has one parameter, and its two degenerate settings are exactly the
two baselines this project already runs:

    tau = 0      refine whenever I >= 0, i.e. always   -> condition B
    tau > 1      never refine, always re-sample        -> condition A+

So condition E interpolates between two published positions, per iteration and
per task, and the ablation over tau has its endpoints measured for free by the
main sweep. There is no hidden tuning: the default below was fixed before the
sweep ran, from the localisation ladder alone (code 1.0, SQL 0.5, maths 0.0),
and the ablation reports the curve rather than the best point.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Optional

from arbiter.core.schemas import Verdict

# Chosen before any sweep was run, and not tuned afterwards. It sits below the
# SQL rung (0.5) and above the maths rung (0.0) of the localisation ladder, so
# a family whose verifier can point at something refines and a family whose
# verifier cannot does not. The ablation reports tau = 0, 0.35, 0.70 and 1.01.
DEFAULT_TAU = 0.35

REFINE = "refine"
RESAMPLE = "resample"


@dataclass
class SignalGate:
    """Per-run state for the gate: what feedback has already been seen."""

    tau: float = DEFAULT_TAU
    _seen_feedback: set[str] = field(default_factory=set)

    def measure(
        self,
        verdict: Verdict,
        *,
        improved: bool,
        stale_iterations: int,
        patience: int,
    ) -> "GateReading":
        """Score the feedback just received and choose how to spend the budget.

        `improved` and `stale_iterations` come from RunState.note_attempt, so the
        gate reads the same accounting the budget governor does rather than
        keeping a second, possibly divergent, copy of it.
        """
        localisation = _localisation(verdict)

        # Movement decays as attempts stop improving. There is deliberately no
        # credit for the first attempt: before a second attempt exists there is
        # no evidence either way that refining moves the score, so movement
        # contributes nothing and localisation carries the decision. That is
        # what makes the gate re-sample immediately on a family whose verifier
        # can only say "wrong".
        if improved:
            movement = 1.0
        elif patience > 0:
            movement = max(0.0, 1.0 - (stale_iterations / patience))
        else:
            movement = 0.0

        digest = hashlib.sha256((verdict.detail or "").encode("utf-8")).hexdigest()
        novelty = 0.0 if digest in self._seen_feedback else 1.0
        self._seen_feedback.add(digest)

        recency = max(movement, novelty)
        informativeness = round(localisation * recency, 4)
        decision = REFINE if informativeness >= self.tau else RESAMPLE

        return GateReading(
            localisation=localisation,
            movement=round(movement, 4),
            novelty=novelty,
            recency=round(recency, 4),
            informativeness=informativeness,
            tau=self.tau,
            decision=decision,
        )


@dataclass(frozen=True)
class GateReading:
    """One gate decision, recorded in the trace so it can be audited later."""

    localisation: float
    movement: float
    novelty: float
    recency: float
    informativeness: float
    tau: float
    decision: str

    @property
    def refine(self) -> bool:
        return self.decision == REFINE

    def as_event(self) -> dict[str, float | str | bool]:
        return {
            "localisation": self.localisation,
            "movement": self.movement,
            "novelty": self.novelty,
            "recency": self.recency,
            "informativeness": self.informativeness,
            "tau": self.tau,
            "decision": self.decision,
        }

    def summary(self) -> str:
        return (
            f"I={self.informativeness:.2f} "
            f"(loc {self.localisation:.2f} x recency {self.recency:.2f}) "
            f"vs tau={self.tau:.2f} -> {self.decision}"
        )


def _localisation(verdict: Verdict) -> float:
    """How precisely the verdict points at what went wrong.

    Validators publish this themselves in `Verdict.evidence`, because only the
    validator knows what kind of signal it produced -- a SQLite syntax error
    names the offending token, while the same validator's result-set mismatch
    names nothing inside the query. Falling back on the LLM critic's advisory
    verdict would be wrong at any value: an unreliable opinion is not feedback
    that can be acted on, which is Huang et al.'s point.
    """
    if not verdict.is_objective:
        return 0.0
    value = verdict.evidence.get("localisation")
    if isinstance(value, (int, float)):
        return max(0.0, min(1.0, float(value)))
    # An objective validator that does not declare its localisation is treated
    # as unlocalised rather than assumed strong, so a new validator cannot
    # silently inflate the gate.
    return 0.0
