# Manifests and registers

## Purpose

Source/resource records, licence decisions, provenance entries, hashes and dataset-version manifests.

## Ownership

Everything under `manifests/`.

## Local Contracts

- `sources.csv` and `licenses.csv` are the registers; `provenance.example.jsonl` shows the provenance entry shape.
- Update the rights register before processing newly collected material.
- Unknown rights status is a hard stop; `REPLACE_WITH_*` placeholders must be resolved with real resource IDs and hashes.
- `sources.csv` mirrors the curated shortlist in `docs/source-catalogue.md`; new sources enter as `enabled: false` with a review status.
- `licence-evidence.md` holds the quoted statement each approval rests on, with the page URL and read date. An approved row must point to an entry here.
- `sft-review-v1.json` records the human review: sampled ids, their verdicts, sample composition and the caveats that limit what a pass means.
- `rag-eval.json` records retrieval checks: functional behaviour, recall at 10 and MRR, latency, output safety and the gathered India-focused subset.
- `coverage-rag-summary.json`, `escalation-summary.json`, and `corpus-gap-summary.json` hold compact verified metrics (no raw dumps) from the coverage-stratified RAG, crisis-escalation, and zero-record gap probes.
- `sft-manifest.csv` records the instruction dataset: counts per task, split and source family, plus its sha256 and the corpus sha256 it was built from.
- `corpus-manifest.csv` records the built corpus: per-source records in corpus versus collected, rows scanned, sha256, and the total with split counts and output hash.
- `dataset-manifest.csv` records every collected dataset: version, URL, sha256, bytes, row and record counts, retrieval time and output hash. Update it from each `collection-report.json`.

## Work Guidance

- Record one decision per exact resource and version, with reviewer and rationale.
- Keep internal-only and release-eligible material distinguishable.

## Verification


## Child DOX Index

No child DOX files.
