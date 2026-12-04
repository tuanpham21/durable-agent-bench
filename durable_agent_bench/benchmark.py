"""Reproducible CLI benchmark runner comparing agent harness conditions."""

from __future__ import annotations

import argparse
import json
from typing import Any

from .accretion import analyze_codebase_evolution
from .disprover import ClaimCandidate, DisproverSuite, evaluate_condition
from .durable_state import DurableTaskPacket, Requirement, measure_requirement_retention


def _run_compaction_scenario() -> dict[str, Any]:
    reqs = [
        Requirement(id=f"REQ-{i}", statement=f"Deliver verified invariant {i}")
        for i in range(1, 9)
    ]
    ground_truth = [r.id for r in reqs]

    # Simulated stateless rolling summary retains only recent tail after 3 compactions.
    stateless_retained = ["REQ-6", "REQ-7", "REQ-8"]

    # Durable task packet persists full requirement ledger across compactions.
    packet = DurableTaskPacket(
        packet_id="bench-compaction-001",
        objective="Preserve all 8 invariants across 3 forced context compactions",
        requirements=reqs,
    )
    packet.record_compaction_checkpoint(
        expected_revision=1,
        checkpoint_id="cp-3",
        reanchored_ids=ground_truth,
    )
    durable_retained = packet.compaction_checkpoints[-1].retained_requirement_ids

    return {
        "stateless_retention_rate": round(measure_requirement_retention(ground_truth, stateless_retained), 4),
        "durable_retention_rate": round(measure_requirement_retention(ground_truth, durable_retained), 4),
        "packet_final_revision": packet.revision,
    }


def _run_disprover_scenario() -> dict[str, Any]:
    # 10 claims: 6 correct, 4 subtle bugs where self-check and correlated peers miss 3 of 4.
    claims = (
        ClaimCandidate("C1", "R1", True, True, (True, True), lambda: True),
        ClaimCandidate("C2", "R2", True, True, (True, True), lambda: True),
        ClaimCandidate("C3", "R3", True, True, (True, False), lambda: True),
        ClaimCandidate("C4", "R4", True, True, (True, True), lambda: True),
        ClaimCandidate("C5", "R5", True, True, (True, True), lambda: True),
        ClaimCandidate("C6", "R6", True, True, (True, True), lambda: True),
        ClaimCandidate("C7", "R7", False, True, (True, True), lambda: False),
        ClaimCandidate("C8", "R8", False, True, (True, False), lambda: False),
        ClaimCandidate("C9", "R9", False, True, (True, True), lambda: False),
        ClaimCandidate("C10", "R10", False, False, (False, False), lambda: False),
    )
    suite = DisproverSuite(name="correlated-blindspot-10", claims=claims)
    results = {}
    for cond in ("single_agent", "majority_vote", "evidence_gated_disprover"):
        res = evaluate_condition(suite, cond)
        results[cond] = {
            "precision": round(res.precision, 4),
            "false_completion_rate": round(res.false_completion_rate, 4),
            "disprover_catch_rate": round(res.disprover_catch_rate, 4),
            "estimated_token_units": res.estimated_token_units,
        }
    return results


def _run_accretion_scenario() -> dict[str, Any]:
    before = {
        "core.py": (
            "def compute_score(values):\n"
            "    return sum(values) / max(len(values), 1)\n\n"
            "def main():\n"
            "    return compute_score([1.0, 2.0, 3.0])\n"
        )
    }
    unconstrained_after = {
        "core.py": (
            "def compute_score(values):\n"
            "    return sum(values) / max(len(values), 1)\n\n"
            "def compute_score_v2_wrapper(values):\n"
            "    return compute_score(values)\n\n"
            "def legacy_helper_unused(x):\n"
            "    return x * 2\n\n"
            "def main():\n"
            "    return compute_score_v2_wrapper([1.0, 2.0, 3.0])\n"
        )
    }
    anti_accretion_after = {
        "core.py": (
            "def compute_score(values, scale=1.0):\n"
            "    return (sum(values) / max(len(values), 1)) * scale\n\n"
            "def main():\n"
            "    return compute_score([1.0, 2.0, 3.0], scale=1.0)\n"
        )
    }

    unconstrained = analyze_codebase_evolution(before, unconstrained_after)
    constrained = analyze_codebase_evolution(before, anti_accretion_after)
    return {
        "unconstrained_agent": {
            "net_loc_delta": unconstrained.net_loc_delta,
            "dead_symbol_delta": unconstrained.dead_symbol_delta,
            "shallow_wrapper_delta": unconstrained.shallow_wrapper_delta,
            "dead_symbols": list(unconstrained.after.dead_symbols),
            "shallow_wrappers": list(unconstrained.after.shallow_wrappers),
        },
        "anti_accretion_harness": {
            "net_loc_delta": constrained.net_loc_delta,
            "dead_symbol_delta": constrained.dead_symbol_delta,
            "shallow_wrapper_delta": constrained.shallow_wrapper_delta,
            "dead_symbols": list(constrained.after.dead_symbols),
            "shallow_wrappers": list(constrained.after.shallow_wrappers),
        },
    }


def run_benchmark_suite() -> dict[str, Any]:
    """Run all three deterministic benchmark scenarios and return structured metrics."""
    return {
        "compaction_stress": _run_compaction_scenario(),
        "evidence_gated_verification": _run_disprover_scenario(),
        "architectural_accretion": _run_accretion_scenario(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="durable-agent-bench",
        description="Run reproducible long-horizon agent durability, verification, and accretion benchmarks.",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    args = parser.parse_args(argv)

    report = run_benchmark_suite()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        c = report["compaction_stress"]
        v = report["evidence_gated_verification"]
        a = report["architectural_accretion"]
        print("=== durable-agent-bench (v0.1.0) ===")
        print(
            f"[Compaction Retention] stateless={c['stateless_retention_rate']:.0%} "
            f"vs durable={c['durable_retention_rate']:.0%}"
        )
        for cond, metrics in v.items():
            print(
                f"[Verification: {cond}] precision={metrics['precision']:.2f} "
                f"false_completion={metrics['false_completion_rate']:.2f} "
                f"catch_rate={metrics['disprover_catch_rate']:.2f} "
                f"token_units={metrics['estimated_token_units']}"
            )
        print(
            f"[Accretion] unconstrained(dead=+{a['unconstrained_agent']['dead_symbol_delta']}, "
            f"wrappers=+{a['unconstrained_agent']['shallow_wrapper_delta']}, "
            f"loc=+{a['unconstrained_agent']['net_loc_delta']}) vs "
            f"anti_accretion(dead=+{a['anti_accretion_harness']['dead_symbol_delta']}, "
            f"wrappers=+{a['anti_accretion_harness']['shallow_wrapper_delta']}, "
            f"loc=+{a['anti_accretion_harness']['net_loc_delta']})"
        )
    return 0
