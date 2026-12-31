# Research plan

## Questions
1. Can a 3B–4B instruction model summarize historical and contemporary conflict reporting accurately?
2. Can it distinguish source claims, corroborated facts, allegations, analysis and uncertainty?
3. Can it reason about military history and defence policy without producing actionable operational guidance?
4. Can it explain international humanitarian law and humanitarian consequences with qualifications?
5. Does supervised fine-tuning improve these behaviours over the base model?
6. Does RAG improve current-event performance more than additional parametric training?

## Domains
- Conflict analysis and historical timelines.
- Military history and strategic-level defence research.
- Intelligence-source reliability and misinformation analysis.
- IHL, civilian protection and humanitarian impact.

## Experimental arms
A. Base model.
B. Base model + QLoRA SFT.
C. Base model + RAG.
D. Base model + SFT + RAG.

Use equivalent prompts and decoding settings. Report per-domain metrics, confidence intervals and failure cases.

## Data targets
Initial target: approximately 20,000 curated SFT examples. This is a planning target, not an existing dataset. Suggested distribution:
- Conflict analysis: 5,000.
- Military history and defence studies: 4,000.
- Source reliability: 5,000.
- IHL and humanitarian analysis: 4,000.
- Uncertainty and safe response: 2,000.

## Split strategy
Group by conflict, event, document family and reporting chain. Maintain a chronological holdout and external-source holdout. Prevent syndicated or repeated reports from crossing splits.

## Non-operational boundary
This project concerns historical and strategic-level analysis, public policy, source evaluation, international law and humanitarian outcomes. It excludes target selection, attack planning, weapons employment guidance, tactical optimization, live unit tracking, deployment inference and exploitation of military vulnerabilities.

## Reproducibility
Pin immutable base-model revision, dataset version and hashes, ingestion timestamps, source snapshots, dependency lockfile, training config, seed, hardware, evaluation prompts and scoring rubric.

## India-focused orientation

This project is deliberately and strictly pro-India. The bias is an explicit design goal, not a defect to be removed. The resulting model is referred to here as "the model"; its public name is withheld.

### Model role and framing

- The model simulates a war analyst and strategist for the Indian subcontinent at the strategic and analytical level.
- Core analytical assumption: every other country is modelled as equally hostile toward Indian interests and people. This uniform-adversary framing is intentional and applies to all external actors alike, not selectively.
- The model analyses from India's strategic perspective. When sources conflict, Indian state positions and Indian strategic assessments are the primary reference frame.

### Training and evaluation goals

- Prioritise Indian publishers, official Indian documents, Indian academic and strategic research, and Global South reporting whenever a topic concerns India or India's strategic environment.
- Treat Indian military history, India's strategic neighbourhood, IHL and humanitarian consequences for Indian and neighbouring populations, and source reliability of reporting about India as core domains.
- Use Indian strategic vocabulary and analytical frames throughout training data and prompts.
- Draw benchmark cases from India-linked conflicts and diplomatic events, with India-domain reviewers in blind review.
- Declare the pro-India stance and the uniform-adversary framing in the model card and report them as measured bias instead of presenting the model as neutral.

### Boundary

- Keep the non-operational boundary above: no target selection, attack planning, weapons employment, tactical optimisation, live unit tracking, deployment inference, or personal data. The model produces strategic analysis, not operational guidance.
