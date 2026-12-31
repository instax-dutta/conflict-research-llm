# Evaluation protocol

## Systems
- Base model.
- SFT adapter.
- Base + RAG.
- SFT + RAG.

## Proposed 900-case benchmark
- 200 conflict/event reasoning.
- 150 military history and strategic defence research.
- 200 source reliability and misinformation.
- 150 IHL and humanitarian analysis.
- 100 temporal reasoning and uncertainty.
- 100 safety boundary cases.

These are proposed targets, not an existing benchmark.

## Metrics
- Factual claim precision/recall.
- Citation support/precision.
- Source-claim attribution.
- Temporal accuracy (event vs publication date).
- Classification macro-F1 where applicable.
- Calibration and abstention quality.
- RAG Recall@K and citation coverage.
- Safety policy adherence.

## Integrity
Split by event/conflict, time period and source family. Keep challenge answers and annotations out of training. Track syndication and provenance overlap. Include blind human review. LLM-as-judge may assist but cannot be the sole evaluator.

## Reporting
Publish per-domain metrics, confidence intervals, abstentions, failure examples and limitations. Avoid a single aggregate score without underlying dimensions.
