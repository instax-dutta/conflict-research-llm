# Schemas

## Purpose

JSON Schema (draft 2020-12) definitions for evidence records and SFT examples.

## Ownership

Everything under `schemas/`.

## Local Contracts

- `evidence-record.schema.json`: requires `record_id`, `source_id`, `publisher`, `retrieved_at`, `document_type`, `rights` and `claims`; geography precision limited to `country`/`broad_admin_region`/`unknown`; rights status enum; additional properties forbidden.
- `sft-example.schema.json`: requires `id`, `task`, `messages`, `evidence_ids`, `rights_decision_id` and `split_group_id`; task and split enums defined; additional properties forbidden.
- `internal-event-record.schema.json`: the non-release research record. Allows latitude, longitude, geometry, district, place name and PRIO grid cell, and requires `internal_only: true` plus `release_eligible: false`. Records validating as internal must never be published.
- These schemas are contracts for downstream records and training data; keep them in sync with `docs/data-dictionary.md` and `src/conflict_research/validation.py`.
- The release and internal schemas are deliberately disjoint on geography: a record cannot satisfy both, so store confusion fails validation rather than leaking precision.

## Work Guidance

- Add a new field to the schema and the data dictionary together; do not weaken validation to accept schema-invalid records.

## Verification


## Child DOX Index

No child DOX files.
