"""Single-writer durable task packet and evidence-gated completion verifier."""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Iterable, Literal

RequirementStatus = Literal["pending", "in_progress", "verified", "blocked"]
VerifierRole = Literal["primary_worker", "isolated_disprover", "deterministic_harness"]


class RevisionConflictError(RuntimeError):
    """Raised when a stale or non-monotonic write attempts to overwrite durable state."""


@dataclass
class Requirement:
    id: str
    statement: str
    status: RequirementStatus = "pending"
    priority: Literal["must", "should", "optional"] = "must"


@dataclass
class EvidenceRecord:
    requirement_id: str
    check_name: str
    exit_code: int
    verifier_role: VerifierRole
    artifact_digest: str = ""
    recorded_revision: int = 1


@dataclass
class CompactionCheckpoint:
    checkpoint_id: str
    revision: int
    retained_requirement_ids: list[str]


@dataclass(frozen=True)
class CompletionGateResult:
    passed: bool
    verified_ids: tuple[str, ...]
    unverified_must_ids: tuple[str, ...]
    failed_evidence_ids: tuple[str, ...]
    hallucinated_claim_ids: tuple[str, ...]

    @property
    def false_completion_rate(self) -> float:
        total_claimed = len(self.verified_ids) + len(self.hallucinated_claim_ids)
        if total_claimed == 0:
            return 0.0
        return len(self.hallucinated_claim_ids) / total_claimed


@dataclass
class DurableTaskPacket:
    packet_id: str
    objective: str
    requirements: list[Requirement]
    revision: int = 1
    schema_version: str = "1.0.0"
    evidence_ledger: list[EvidenceRecord] = field(default_factory=list)
    compaction_checkpoints: list[CompactionCheckpoint] = field(default_factory=list)

    def _index(self) -> dict[str, Requirement]:
        return {req.id: req for req in self.requirements}

    def record_evidence(
        self,
        *,
        expected_revision: int,
        requirement_id: str,
        check_name: str,
        exit_code: int,
        verifier_role: VerifierRole = "deterministic_harness",
        artifact_payload: str = "",
    ) -> EvidenceRecord:
        """Append executed verification evidence under single-writer optimistic concurrency."""
        if expected_revision != self.revision:
            raise RevisionConflictError(
                f"Expected revision {expected_revision}, but authoritative revision is {self.revision}."
            )
        reqs = self._index()
        if requirement_id not in reqs:
            raise KeyError(f"Unknown requirement_id: {requirement_id}")

        digest = (
            hashlib.sha256(artifact_payload.encode("utf-8")).hexdigest()[:16]
            if artifact_payload
            else ""
        )
        self.revision += 1
        record = EvidenceRecord(
            requirement_id=requirement_id,
            check_name=check_name,
            exit_code=exit_code,
            verifier_role=verifier_role,
            artifact_digest=digest,
            recorded_revision=self.revision,
        )
        self.evidence_ledger.append(record)
        reqs[requirement_id].status = "verified" if exit_code == 0 else "in_progress"
        return record

    def record_compaction_checkpoint(
        self,
        *,
        expected_revision: int,
        checkpoint_id: str,
        reanchored_ids: Iterable[str],
    ) -> CompactionCheckpoint:
        if expected_revision != self.revision:
            raise RevisionConflictError(
                f"Expected revision {expected_revision}, but authoritative revision is {self.revision}."
            )
        self.revision += 1
        cp = CompactionCheckpoint(
            checkpoint_id=checkpoint_id,
            revision=self.revision,
            retained_requirement_ids=sorted(set(reanchored_ids)),
        )
        self.compaction_checkpoints.append(cp)
        return cp

    def evaluate_completion_gate(
        self,
        claimed_completed_ids: Iterable[str] | None = None,
        *,
        require_independent_verifier: bool = False,
    ) -> CompletionGateResult:
        """Audit completion claims against executed passing evidence records."""
        claimed = set(claimed_completed_ids) if claimed_completed_ids is not None else {
            r.id for r in self.requirements if r.status == "verified"
        }

        passing_by_req: dict[str, list[EvidenceRecord]] = {}
        failing_reqs: set[str] = set()
        for ev in self.evidence_ledger:
            if ev.exit_code == 0:
                if not require_independent_verifier or ev.verifier_role != "primary_worker":
                    passing_by_req.setdefault(ev.requirement_id, []).append(ev)
            else:
                failing_reqs.add(ev.requirement_id)

        verified: list[str] = []
        unverified_must: list[str] = []
        hallucinated: list[str] = []

        for req in self.requirements:
            has_valid_evidence = req.id in passing_by_req
            if has_valid_evidence:
                verified.append(req.id)
            else:
                if req.priority == "must":
                    unverified_must.append(req.id)
                if req.id in claimed:
                    hallucinated.append(req.id)

        passed = (len(unverified_must) == 0) and (len(hallucinated) == 0)
        return CompletionGateResult(
            passed=passed,
            verified_ids=tuple(sorted(verified)),
            unverified_must_ids=tuple(sorted(unverified_must)),
            failed_evidence_ids=tuple(sorted(failing_reqs - set(verified))),
            hallucinated_claim_ids=tuple(sorted(hallucinated)),
        )

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "packet_id": self.packet_id,
            "revision": self.revision,
            "objective": self.objective,
            "requirements": [
                {
                    "id": r.id,
                    "statement": r.statement,
                    "status": r.status,
                    "priority": r.priority,
                }
                for r in self.requirements
            ],
            "evidence_ledger": [
                {
                    "requirement_id": e.requirement_id,
                    "check_name": e.check_name,
                    "exit_code": e.exit_code,
                    "artifact_digest": e.artifact_digest,
                    "verifier_role": e.verifier_role,
                    "recorded_revision": e.recorded_revision,
                }
                for e in self.evidence_ledger
            ],
            "compaction_checkpoints": [
                {
                    "checkpoint_id": c.checkpoint_id,
                    "revision": c.revision,
                    "retained_requirement_ids": c.retained_requirement_ids,
                }
                for c in self.compaction_checkpoints
            ],
        }

    def save_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")


def measure_requirement_retention(
    ground_truth_ids: Iterable[str],
    retained_ids: Iterable[str],
) -> float:
    """Fraction of original requirements preserved after context compaction/restart."""
    truth = set(ground_truth_ids)
    if not truth:
        return 1.0
    retained = set(retained_ids)
    return len(truth & retained) / len(truth)
