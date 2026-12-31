# Conflict Research LLM

A provenance-first research project for evaluating small language models on historical and contemporary conflict analysis, military history, intelligence-source reliability, international humanitarian law (IHL), and humanitarian impact.

**Status:** sealed release `v2.0.0` published at [`saidutta69/global-conflict-provenance-corpus`](https://huggingface.co/datasets/saidutta69/global-conflict-provenance-corpus) (`5,287,009` event records + `30,000` `v2` templated SFT pairs + `geo/` + `eval/`, `CC BY-SA 4.0`). First QLoRA adapter trained and evaluated against Base (`manifests/eval-v1.json`, `manifests/escalation-summary.json`, `manifests/coverage-rag-summary.json`, `manifests/corpus-gap-summary.json`).

## Research configuration

- Resulting model: an India-first strategic conflict-analysis model, name withheld from public documentation.
- Base checkpoint: `saidutta69/Qwen3-4B-Thinking-heretic`, pinned at `a9317af91dbed5b370d4fedc2e40b7944fb8fd54`. It is an abliterated Qwen3-4B-Thinking-2507 under Apache-2.0.
- Training: supervised fine-tuning with QLoRA/PEFT.
- Current events: retrieval-augmented generation (RAG), not model-weight memorisation.
- Initial target: approximately 20,000 reviewed examples; this is a target, not an existing corpus.
- Evaluation: base, SFT, RAG and SFT+RAG comparisons.

## Research boundary

This project is for non-operational historical, legal, humanitarian, source-reliability and strategic-level geopolitical research. It does not develop target selection, attack planning, weapons employment, tactical optimization, real-time force tracking, or exploitation of military vulnerabilities.

Do not collect or publish current military unit positions/movements/readiness, target coordinates, operational plans, installation vulnerabilities, or identifying information about vulnerable people. Use country or broad administrative-region geography in release artifacts. Quarantine questionable material rather than attempting automatic sanitization into training examples.

## Repository layout

- `configs/`: source, licence and training templates.
- `docs/`: research plan, governance, evaluation protocol, source catalogue, collection runbook.
- `schemas/`: evidence and SFT JSON Schemas.
- `src/`: rights-aware ingestion, the constraint-processing collector and validation.
- `training/`: QLoRA SFT starter.
- `evaluation/`: benchmark validation scaffold.
- `manifests/`: source, licence and dataset manifests.
- `data/`: local data only; ignored by Git.

## Quick start

Python 3.11+ recommended:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev,train]"
cp configs/sources.example.yaml configs/sources.yaml
cp configs/licenses.example.yaml configs/licenses.yaml
```

The example configurations are templates. Source collection remains disabled until current terms, training rights, redistribution rights, attribution, privacy and sensitivity are checked for the exact resource/version.

## Rights policy

Public access is not proof of ML-training or redistribution permission. Unknown or ambiguous rights means deny training and release. Keep internal-only research material separate from release-eligible records. GDELT event metadata must not be confused with third-party article text. HDX and UNHCR require dataset-level review. ACLED, SIPRI, ICRC full text, ReliefWeb full text and UN Digital Library bulk content are disabled unless permissions/terms explicitly cover the intended activities.

## Status

- [x] Private repository bootstrapped
- [x] Research scope and non-operational boundary
- [x] Resource-level legal/rights review (UCDP, GDELT, COW and 15 HDX datasets approved; remaining sources blocked in `docs/source-blockers.md`)
- [x] UCDP source snapshots collected, hashed and manifested
- [x] Corpus built with splits (`manifests/corpus-manifest.csv`)
- [x] Curated templated SFT dataset (`manifests/sft-manifest.csv`, per-cell 80/10/10 split fix applied in v2)
- [x] QLoRA training run (`conflict-corpus-4b`, evaluated in `manifests/eval-v1.json`)
- [ ] Independent non-templated benchmark evaluation
- [ ] Release review for model weights/adapters

Original project code and documentation are intended for Apache-2.0; this does not license third-party source materials or training data. See `LICENSE` and `docs/data-governance.md`.
