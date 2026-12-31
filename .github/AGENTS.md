# CI

## Purpose

Repository continuous-integration workflow.

## Ownership

Everything under `.github/`.

## Local Contracts

- `workflows/ci.yml` runs on push, pull_request and workflow_dispatch; Python 3.11; installs `.[dev]`; runs `pytest -q` and `ruff check .`.

## Work Guidance

- Keep CI checks aligned with the project's actual verification commands.

## Verification

- `pytest -q`
- `ruff check .`

## Child DOX Index

No child DOX files.
