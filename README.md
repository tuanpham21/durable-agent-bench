# durable-agent-bench

**Reproducible evaluation harness for durable context retention, evidence-gated multi-agent verification, and architectural anti-accretion in long-horizon AI agents.**

## Motivation

Autonomous coding and research agents degrade over multi-turn, multi-session horizons through three coupled failure modes:

1. **Compaction Drift & Silent Requirement Omission:** Rolling context summaries drop earlier constraints and acceptance criteria across context-window compactions and process restarts.
2. **Unverified Completion Claims & Correlated Blind Spots:** Single-agent self-checks—and even naive majority voting across peer agents—systematically miss subtle failures when no executed primary evidence gates task completion.
3. **Architectural Accretion:** Unconstrained multi-session agent edits accumulate dead symbols, shallow pass-through wrappers, and net code bloat without increasing functional depth.

`durable-agent-bench` provides a lightweight, zero-dependency Python specification and deterministic evaluation suite for measuring these three axes under controlled harness conditions.

## Components

| Module / Artifact | Purpose |
| :--- | :--- |
| [`schemas/task_packet.schema.json`](schemas/task_packet.schema.json) | Formal JSON Schema (Draft 2020-12) for a single-writer Durable Task Packet separating persistent requirement/evidence state from ephemeral model context. |
| `durable_agent_bench.durable_state` | Monotonic optimistic-concurrency task packet, compaction re-anchoring checkpoints, and evidence-gated completion auditor (`RequirementRetentionRate`, `FalseCompletionRate`). |
| `durable_agent_bench.disprover` | Condition evaluator comparing `single_agent`, `majority_vote`, and `evidence_gated_disprover` across correlated blind spots and token overhead. |
| `durable_agent_bench.accretion` | Deterministic Python AST analyzer tracking net LOC delta, dead top-level symbols, and shallow pass-through wrappers across multi-session edits. |
| `durable_agent_bench.benchmark` | CLI runner emitting deterministic human-readable and JSON benchmark summaries. |

## Quickstart

Requires Python 3.10+ (zero external runtime dependencies; `pytest` for running tests):

```bash
python -m pytest -v
python -m durable_agent_bench
python -m durable_agent_bench --json
```

## Experimental Methodology

See [`METHODOLOGY.md`](METHODOLOGY.md) for formal research questions, experimental conditions, evaluation metrics, and planned LLM benchmark integration (SWE-bench / multi-turn scientific synthesis).

## Citation & License

- Licensed under the **Apache License 2.0** ([`LICENSE`](LICENSE)).
- Formal citation metadata is provided in [`CITATION.cff`](CITATION.cff).
