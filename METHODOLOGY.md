# Experimental Methodology

## Research Questions

- **RQ1 (Compaction Durability):** To what extent does decoupling requirement/evidence state into a single-writer durable task packet reduce silent requirement omission across forced context compactions and session restarts?
- **RQ2 (Adversarial Verification):** How does an isolated, evidence-gated disprover protocol compare against single-agent self-verification and naive peer majority voting in catching false completions per unit of token budget?
- **RQ3 (Longitudinal Code Hygiene):** Can deterministic AST accretion gates (detecting dead exports, shallow wrappers, and unrequested LOC bloat) curb architectural decay over multi-session agent trajectories?

## Experimental Conditions

1. **`stateless_baseline` (`single_agent`):** Standard rolling context window with agent self-reported completion.
2. **`durable_reanchor` (`majority_vote`):** Explicit task-state persistence or multi-agent peer voting without executed primary evidence gating.
3. **`durable_plus_disprover` (`evidence_gated_disprover`):** Single-writer durable task packet + mandatory re-anchoring across compactions + isolated adversarial verifier gated on executed deterministic checks (`exit_code == 0`) and AST hygiene audits.

## Quantitative Metrics

| Metric | Definition |
| :--- | :--- |
| **Requirement Retention Rate** | Fraction of ground-truth requirement IDs preserved after $k$ forced compaction or restart boundaries. |
| **False Completion Rate** | Fraction of accepted "completed" claims lacking valid executed passing evidence or failing held-out deterministic probes. |
| **Disprover Catch Rate** | Fraction of actually-incorrect candidate claims rejected before final handoff. |
| **Structural Accretion Delta** | Change in non-empty LOC, dead top-level symbol count, and shallow pass-through wrapper count across before/after AST snapshots. |
| **Token-Efficiency Frontier** | Verification precision and catch rate normalized by cumulative input/output token units. |

## Reproducibility & Open Artifacts

All schemas, deterministic evaluators, and reference stress scenarios in this repository are non-commercial, contain zero proprietary data, and execute identically on any Python 3.10+ environment. Planned extensions integrate API-driven long-horizon LLM trajectories over public software-engineering and scientific literature-synthesis benchmarks.
