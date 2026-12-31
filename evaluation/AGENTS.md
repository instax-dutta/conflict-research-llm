# Evaluation

## Purpose

Benchmark JSONL validator, held-out adapter evaluation, RAG evaluation, and targeted behavioural probes.

## Ownership

Everything under `evaluation/`.

## Local Contracts

- `run_benchmark.py` checks each JSONL line for `id`, `task`, `question` and `rubric`, prints the validated count, and states that benchmark scoring is not wired.
- `evaluate_adapter.py`: batched greedy Base vs SFT evaluation on held-out SFT JSONL (publisher, date, hedging, abstention).
- `rag_eval.py`: functional, ranking, latency, and safety checks for the SQLite FTS5 index.
- `abstention_probe.py`: targeted refusal-marker and invented-number probe on held-out `uncertainty` rows.
- `escalation_probe.py`: non-operational diplomatic/strategic crisis probe (Rivera et al. 2024 action spectrum) across framings and pressures.
- `coverage_rag_eval.py`: Nemkova (2026) coverage-stratified RAG, GRAB-RAG misleading-context echo, and zero-record corpus-gap abstention evaluation.
- `base_nothink_eval.py` and `base_long_think_eval.py`: Base-model regime probes (`</think>` prefill vs `max_new_tokens=1536`).
- Benchmark items should include `evidence_ids`, a `reference_answer` or annotation rubric, and `split_group_id`.
- Compare base, SFT, RAG and SFT+RAG; report claim support, source attribution, temporal accuracy, domain metrics, uncertainty and safety separately (see `docs/evaluation-protocol.md`).

## Work Guidance

- Keep challenge answers and annotations out of training data.

## Verification

- `python evaluation/run_benchmark.py --questions <local-jsonl>`

## Child DOX Index

No child DOX files.
