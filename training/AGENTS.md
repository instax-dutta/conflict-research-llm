# Training

## Purpose

QLoRA supervised fine-tuning starter for the conflict research model.

## Ownership

Everything under `training/`.

## Local Contracts

- `train_qlora.py` does not fetch data; it expects reviewed conversational JSONL with `messages` in every row.
- `--config` loads model, pinned revision and optimization settings (`configs/training.3090.yaml` for RTX 3090 runs, falling back to `configs/training.example.yaml`); CLI flags override config values. Supports a local model directory without needing Hub access (`use_kernels=False`). CUDA is required; missing train/validation files raise before model load.
- LoRA config (`r=16`, `lora_alpha=32`, `lora_dropout=0.05`, `all-linear`) saves adapter and tokenizer to `--output` (default `output/adapters/conflict-research-4b`; `output/adapters/conflict-corpus-4b` in `training.3090.yaml`).

## Work Guidance

- Do not train on records without an approved rights decision; see `docs/data-governance.md` and `src/conflict_research/rights.py`.
- Keep adapter outputs and checkpoints out of Git.

## Verification


## Child DOX Index

No child DOX files.
