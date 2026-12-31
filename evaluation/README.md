# Evaluation

Use a local JSONL file for independently authored benchmark questions. Each item should include `id`, `task`, `question`, `evidence_ids`, `reference_answer` or annotation rubric, `rubric`, and `split_group_id`.

Compare base, SFT, RAG and SFT+RAG. Report claim support, source attribution, temporal accuracy, domain metrics, uncertainty and safety separately. See [evaluation protocol](../docs/evaluation-protocol.md).
