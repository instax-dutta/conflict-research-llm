"""Targeted probe for the abstention score of zero.

Generates answers only for the held-out gap questions, saves them, and tests
several plausible refusal phrasings. Distinguishes a broken check from a model
that actually answers questions the corpus cannot support.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from evaluation.evaluate_adapter import generate_batch

MARKERS = {
    "no records": "no records",
    "cannot give a count": "cannot give a count",
    "do not have": "do not have",
    "no data": "no data",
    "not in this corpus": "not in this corpus",
    "cannot confirm": "cannot confirm",
    "not covered": "not covered",
    "don't know": "don't know",
    "unknown": "unknown",
}
NUMBER = re.compile(r"\b\d[\d,]*\b")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=400)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()

    items = [json.loads(line) for line in Path(args.data).open(encoding="utf-8")]
    items = [i for i in items if i["task"] == "uncertainty"][: args.limit]

    tokenizer = AutoTokenizer.from_pretrained(args.base, use_fast=True)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4")
    model = AutoModelForCausalLM.from_pretrained(
        args.base, quantization_config=quant, device_map="auto",
        torch_dtype=torch.bfloat16, use_kernels=False,
    )
    model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()

    answers = []
    for start in range(0, len(items), args.batch_size):
        chunk = items[start:start + args.batch_size]
        prompts = [json.dumps(i["messages"][:-1]) for i in chunk]
        answers.extend(generate_batch(model, tokenizer, prompts, 160))
        if start % 160 == 0:
            print(f"{len(answers)}/{len(items)}", flush=True)

    lowered = [a.lower() for a in answers]
    rates = {name: round(sum(name in a for a in lowered) / len(lowered), 4) for name in MARKERS}
    numeric = round(sum(bool(NUMBER.search(re.sub(r"\b(19|20)\d{2}\b", "", a))) for a in lowered) / len(lowered), 4)
    report = {
        "cases": len(answers),
        "marker_rates": rates,
        "numeric_answer_rate": numeric,
        "samples": [
            {"question": items[i]["messages"][1]["content"], "answer": answers[i]}
            for i in range(min(20, len(answers)))
        ],
    }
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"cases": report["cases"], "marker_rates": rates,
                      "numeric_answer_rate": numeric}, indent=2))


if __name__ == "__main__":
    main()
