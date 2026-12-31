# Tests

## Purpose

Pytest suite covering fail-closed rights decisions and release record validation.

## Ownership

Everything under `tests/`.

## Local Contracts

- `test_rights.py`: pending status, missing redistribution permission and missing attribution are denied; approved with attribution passes.
- `test_validation.py`: broad geography passes; precise coordinates are rejected.
- `test_pipeline.py`: the gathering gate denies disabled and unapproved sources and writes a snapshot plus provenance for an approved one.
- `test_ucdp_bulk.py`: coordinates, precise places and third-party article fields never survive processing; geography reduces to country or admin region; dedupe, missing ids and the dyad-collision regression.
- `test_sft.py`: task builders, schema conformance, synthetic split spread, and regression test ensuring every task appears in `train`, `validation`, and `test`.
- `test_rag.py`: FTS5 term, filter, date-range, injection safety, `admin_region`/`country` search, and no-coordinate guarantees.

## Work Guidance

- Add a test for every new validation rule or rights branch.
- Use synthetic records only; never real source data.

## Verification

- `pytest -q`

## Child DOX Index

No child DOX files.
