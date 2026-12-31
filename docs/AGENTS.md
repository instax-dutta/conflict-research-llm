# Research documentation

## Purpose

Durable research and policy documents: research plan, data governance and release policy, evaluation protocol, and data dictionary.

## Ownership

Everything under `docs/`.

## Local Contracts

- `research-plan.md`: six research questions, four experimental arms (base, SFT, RAG, SFT+RAG), ~20,000-example planning target, split strategy, non-operational boundary, reproducibility requirements, and the model role: strictly pro-India strategic analysis of the Indian subcontinent with a deliberate uniform-adversary framing and declared-bias reporting.
- `data-governance.md`: default deny; separate internal, release-eligible, metadata-only and quarantine stores; source-specific cautions; sensitive-information exclusions; model-release review, release licence and release gate, and the geography-by-store rule. Not legal advice.
- `evaluation-protocol.md`: proposed 900-case benchmark, per-dimension metrics, split integrity and blind human review; LLM-as-judge cannot be the sole evaluator.
- `data-dictionary.md`: evidence and SFT field meanings; never collapse event, publication, retrieval or correction dates; source-reported is not independent verification.
- `source-catalogue.md`: ranked, rights-aware shortlist of conflict, humanitarian, IHL and India-focused datasets; curation does not grant rights and every source stays disabled until approved.
- `collection-runbook.md`: production collection procedure on the collection server, isolation rules, rights gate, setup, run and verification commands, artifacts, collection modes, reproducibility and failure handling.
- `source-blockers.md`: one row per source still absent from the corpus, with the exact blocker, the probe that evidenced it, what would unblock it and who owns it. Update it whenever a source is approved or a blocker changes.

## Work Guidance

- State targets as targets, never as achieved results.
- Keep governance text consistent with `configs/licenses.example.yaml` and `manifests/`.

## Verification


## Child DOX Index

No child DOX files.
