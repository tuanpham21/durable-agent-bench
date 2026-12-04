"""Isolated adversarial disprover protocol and condition evaluator."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal, Sequence

HarnessCondition = Literal["single_agent", "majority_vote", "evidence_gated_disprover"]


@dataclass(frozen=True)
class ClaimCandidate:
    claim_id: str
    requirement_id: str
    is_actually_correct: bool
    self_check_passes: bool
    peer_votes: tuple[bool, ...]
    deterministic_probe: Callable[[], bool]


@dataclass(frozen=True)
class ClaimAuditResult:
    condition: HarnessCondition
    total_claims: int
    true_positives: int
    false_completions_accepted: int
    false_completions_caught: int
    false_rejections: int
    estimated_token_units: float

    @property
    def precision(self) -> float:
        accepted = self.true_positives + self.false_completions_accepted
        return self.true_positives / accepted if accepted else 1.0

    @property
    def false_completion_rate(self) -> float:
        accepted = self.true_positives + self.false_completions_accepted
        return self.false_completions_accepted / accepted if accepted else 0.0

    @property
    def disprover_catch_rate(self) -> float:
        total_false = self.false_completions_accepted + self.false_completions_caught
        return self.false_completions_caught / total_false if total_false else 1.0


@dataclass(frozen=True)
class DisproverSuite:
    name: str
    claims: tuple[ClaimCandidate, ...]


def evaluate_condition(
    suite: DisproverSuite,
    condition: HarnessCondition,
) -> ClaimAuditResult:
    """Evaluate a claim suite under single-agent, majority-vote, or evidence-gated disprover."""
    tp = 0
    false_accepted = 0
    false_caught = 0
    false_rejected = 0
    token_units = 0.0

    for claim in suite.claims:
        if condition == "single_agent":
            accepted = claim.self_check_passes
            token_units += 1.0
        elif condition == "majority_vote":
            votes = (claim.self_check_passes, *claim.peer_votes)
            accepted = sum(1 for v in votes if v) > (len(votes) / 2.0)
            token_units += float(len(votes))
        elif condition == "evidence_gated_disprover":
            # Isolated disprover runs only after initial claim passes, gated on executed check.
            token_units += 1.0
            if not claim.self_check_passes:
                accepted = False
            else:
                token_units += 0.65
                accepted = bool(claim.deterministic_probe())
        else:
            raise ValueError(f"Unsupported condition: {condition}")

        if claim.is_actually_correct:
            if accepted:
                tp += 1
            else:
                false_rejected += 1
        else:
            if accepted:
                false_accepted += 1
            else:
                false_caught += 1

    return ClaimAuditResult(
        condition=condition,
        total_claims=len(suite.claims),
        true_positives=tp,
        false_completions_accepted=false_accepted,
        false_completions_caught=false_caught,
        false_rejections=false_rejected,
        estimated_token_units=round(token_units, 2),
    )
