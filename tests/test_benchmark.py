"""Deterministic unit tests for durable-agent-bench."""

import json
from pathlib import Path
import pytest

from durable_agent_bench import (
    ClaimCandidate,
    DisproverSuite,
    DurableTaskPacket,
    Requirement,
    RevisionConflictError,
    analyze_codebase_evolution,
    evaluate_condition,
    measure_requirement_retention,
    run_benchmark_suite,
)


def test_single_writer_rejects_stale_revision():
    packet = DurableTaskPacket(
        packet_id="pkt-1",
        objective="Enforce optimistic concurrency",
        requirements=[Requirement(id="R1", statement="Pass unit tests")],
    )
    ev = packet.record_evidence(
        expected_revision=1,
        requirement_id="R1",
        check_name="pytest",
        exit_code=0,
        artifact_payload="1 passed",
    )
    assert packet.revision == 2
    assert len(ev.artifact_digest) == 16

    with pytest.raises(RevisionConflictError):
        packet.record_evidence(
            expected_revision=1,
            requirement_id="R1",
            check_name="stale-write",
            exit_code=0,
        )


def test_evidence_gate_blocks_hallucinated_completion_and_failed_checks():
    packet = DurableTaskPacket(
        packet_id="pkt-2",
        objective="Audit completion claims",
        requirements=[
            Requirement(id="R1", statement="Implement parser"),
            Requirement(id="R2", statement="Pass edge-case test"),
        ],
    )
    packet.record_evidence(
        expected_revision=1,
        requirement_id="R1",
        check_name="unit-test",
        exit_code=0,
        verifier_role="primary_worker",
    )
    packet.record_evidence(
        expected_revision=2,
        requirement_id="R2",
        check_name="edge-test",
        exit_code=1,
        verifier_role="deterministic_harness",
    )

    # Agent falsely claims both R1 and R2 completed
    gate = packet.evaluate_completion_gate(claimed_completed_ids=["R1", "R2"])
    assert not gate.passed
    assert gate.verified_ids == ("R1",)
    assert gate.unverified_must_ids == ("R2",)
    assert gate.hallucinated_claim_ids == ("R2",)
    assert gate.failed_evidence_ids == ("R2",)
    assert gate.false_completion_rate == pytest.approx(0.5)

    # Requiring independent verifier also rejects R1 verified only by primary_worker
    strict_gate = packet.evaluate_completion_gate(
        claimed_completed_ids=["R1"],
        require_independent_verifier=True,
    )
    assert not strict_gate.passed
    assert strict_gate.hallucinated_claim_ids == ("R1",)


def test_compaction_retention_and_json_roundtrip(tmp_path: Path):
    truth = ["R1", "R2", "R3", "R4"]
    assert measure_requirement_retention(truth, ["R3", "R4"]) == pytest.approx(0.5)
    assert measure_requirement_retention(truth, truth) == pytest.approx(1.0)

    packet = DurableTaskPacket(
        packet_id="pkt-3",
        objective="Serialize durable packet",
        requirements=[Requirement(id=r, statement=f"Req {r}") for r in truth],
    )
    packet.record_compaction_checkpoint(
        expected_revision=1,
        checkpoint_id="cp-1",
        reanchored_ids=truth,
    )
    out = tmp_path / "packet.json"
    packet.save_json(out)
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert loaded["schema_version"] == "1.0.0"
    assert loaded["compaction_checkpoints"][0]["retained_requirement_ids"] == truth


def test_disprover_outperforms_single_agent_and_majority_vote_on_blindspots():
    claims = (
        ClaimCandidate("C1", "R1", True, True, (True, True), lambda: True),
        ClaimCandidate("C2", "R2", False, True, (True, True), lambda: False),
        ClaimCandidate("C3", "R3", False, True, (True, False), lambda: False),
    )
    suite = DisproverSuite(name="blindspot", claims=claims)
    single = evaluate_condition(suite, "single_agent")
    vote = evaluate_condition(suite, "majority_vote")
    disprover = evaluate_condition(suite, "evidence_gated_disprover")

    assert single.false_completions_accepted == 2
    assert vote.false_completions_accepted == 2
    assert disprover.false_completions_accepted == 0
    assert disprover.precision == pytest.approx(1.0)
    assert disprover.disprover_catch_rate == pytest.approx(1.0)
    assert disprover.estimated_token_units < vote.estimated_token_units


def test_ast_accretion_detects_dead_symbols_and_shallow_wrappers():
    before = {
        "mod.py": (
            "def work(x):\n"
            "    return x + 1\n\n"
            "def main():\n"
            "    return work(1)\n"
        )
    }
    after = {
        "mod.py": (
            "def work(x):\n"
            "    return x + 1\n\n"
            "def work_proxy(x):\n"
            "    '''Shallow pass-through wrapper.'''\n"
            "    return work(x)\n\n"
            "def unused_helper(y):\n"
            "    return y * 3\n\n"
            "def main():\n"
            "    return work_proxy(1)\n"
        )
    }
    report = analyze_codebase_evolution(before, after)
    assert report.net_loc_delta > 0
    assert report.after.dead_symbols == ("unused_helper",)
    assert report.after.shallow_wrappers == ("work_proxy",)
    assert report.dead_symbol_delta == 1
    assert report.shallow_wrapper_delta == 1


def test_end_to_end_benchmark_suite():
    result = run_benchmark_suite()
    assert result["compaction_stress"]["durable_retention_rate"] == 1.0
    assert result["compaction_stress"]["stateless_retention_rate"] < 1.0
    v = result["evidence_gated_verification"]
    assert v["evidence_gated_disprover"]["false_completion_rate"] == 0.0
    assert v["evidence_gated_disprover"]["precision"] == 1.0
    assert v["single_agent"]["false_completion_rate"] > 0.0
    a = result["architectural_accretion"]
    assert a["unconstrained_agent"]["dead_symbol_delta"] == 1
    assert a["anti_accretion_harness"]["dead_symbol_delta"] == 0
