# Data dictionary

## Evidence record
See `schemas/evidence-record.schema.json`.
- `record_id`: stable project identifier.
- `source_id`: registry key.
- `source_record_id`: original publisher identifier.
- `event_date`: date the described event occurred.
- `publication_date`: source publication date.
- `retrieved_at`: UTC acquisition timestamp.
- `geography.precision`: country or broad administrative region in released data.
- `claims[].epistemic_status`: source_reported, corroborated, disputed, allegation, analysis or unknown.
- `rights`: resource-level rights determination and reviewer.

## SFT example
See `schemas/sft-example.schema.json`.
- `messages`: ordered chat messages.
- `task`: research task family.
- `evidence_ids`: evidence links.
- `split_group_id`: prevents event/document leakage across splits.
- `rights_decision_id`: release rights decision.

## Temporal rule
Never collapse event, publication, retrieval or correction dates.

## Epistemic rule
"Source-reported" is not independently verified. Repetition of one original statement is not independent corroboration.
