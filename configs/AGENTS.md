# Configuration templates

## Purpose

Example YAML templates for the source registry, licence policy and QLoRA training. These are templates, not active configuration.

## Ownership

Everything under `configs/`.

## Local Contracts

- `sources.example.yaml`: every source starts `enabled: false` with a `rights_status`; copy to `configs/sources.yaml` before use (gitignored).
- `licenses.example.yaml`: fail-closed policy; unknown status is deny; requires source URL, retrieval timestamp, original version, terms snapshot, attribution, training and redistribution permission, privacy and sensitive-content review.
- `training.example.yaml`: model revision is pinned to an immutable Hugging Face commit (`a9317af91dbed5b370d4fedc2e40b7944fb8fd54`).
- `training.3090.yaml`: RTX 3090 training config (`max_length: 256`, micro-batch 4 x grad-accum 4 = effective 16, `warmup_steps: 90`, `gradient_checkpointing: false`).

## Work Guidance

- Do not enable a source or change a rights status without a recorded resource-level review.
- Keep API credentials out of these files.

## Verification


## Child DOX Index

No child DOX files.
