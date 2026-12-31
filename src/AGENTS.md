# Source package

## Purpose

Python package `conflict_research`: fail-closed rights checks, release record validation, source ingestion adapters, and JSONL processing. All modules are scaffolds; no data is fetched or trained here by default.

## Ownership

Everything under `src/`.

## Local Contracts

- `conflict_research/rights.py`: `RightsDecision` and `require_release_eligible`; status must be `approved`, training and redistribution both allowed, and attribution present, or `PermissionError` is raised.
- `conflict_research/validation.py`: released records require the six core fields, ISO-8601 `retrieved_at`, geography precision of `country`/`broad_admin_region`/`unknown`, and no field from `FORBIDDEN_RELEASE_FIELDS`.
- `conflict_research/ingestion/`: one-function discovery/validation adapters for UCDP, GDELT, HDX, UNHCR and GovInfo. Host/path restrictions and per-resource review apply; no automatic collection of third-party article text. `pipeline.py` is the only generic gathering entry point: it refuses disabled, unapproved or unregistered sources before any adapter call, then writes a raw snapshot and `provenance.jsonl` under `data/raw/`.
- `conflict_research/ingestion/ucdp_bulk.py`: bulk collector for the six official CC BY 4.0 UCDP releases. Verified resumable downloads, per-record schema validation, dedupe, and hard removal of coordinates, precise places and third-party article fields. Geography is reduced to country or first-order admin region. Output is `<dataset>-<version>.jsonl` plus a collection report. `--geo-precision aggregate` (default) writes release-safe records with country or admin-region geography; `--geo-precision full` writes the internal store to `processed-internal/` with coordinates, district, place name and PRIO grid cell, marked `internal_only: true` and validated against the internal schema.
- `conflict_research/processing/jsonl.py`: `read_jsonl` validates each record before yielding and raises with `path:line` on bad JSON or invalid records.
- `conflict_research/ingestion/gdelt_bulk.py`: bounded-window GDELT 2.0 collector. Reads `ActionGeo_*` (0-indexed 51-58) not `Actor1Geo_*`, keeps India-located or assault/fight/mass-violence events, writes one JSONL shard per UTC day, and never stores SOURCEURL so no third-party article link enters the corpus.
- `conflict_research/ingestion/hdx_bulk.py`: per-dataset HDX collector. Approval comes from the CKAN `license_id` (`cc-by`, `cc-by-sa`, `cc-by-igo` only), never from the catalogue as a whole. Every dataset seen is recorded with its licence and decision in `hdx-report.json`. CSV rows become `dataset_row` records with coordinates dropped.
- `conflict_research/rag.py`: GPU-free retrieval over the corpus using SQLite FTS5/BM25 in a single local file. Indexes `claim`, `country`, and `admin_region` (weighted 1.0 / 0.5 / 0.75). Queries are sanitised into quoted literal terms, results carry source, licence, date and coarse geography, and no coordinates or URLs.
- `conflict_research/sft.py`: deterministic template builder for instruction pairs. Enforces 80/10/10 split caps **per `(family, task)` cell** (not globally) so late-read sources (`cow`, `hdx`) and synthetic rows (`uncertainty`, `safe_response`) populate `validation` and `test`. Records `per_task_by_split` in `sft-stats.json`.
- `conflict_research/corpus.py`: the corpus builder. Streaming validate, normalize, filter, dedupe on record id and content hash, then an 80/10/10 split hashed from `source:country:year` so a group never spans splits. Writes `corpus.jsonl` and `corpus-stats.json`.

## Work Guidance

- Keep ingestion adapters read-only and host-restricted.
- Do not relax rights or validation checks to make records pass.

## Verification

- `pytest -q` from the repository root covers rights, validation and the gathering gate.

## Child DOX Index

No child DOX files; the package is small enough to document from this file.
