"""Compare base and SFT adapter on the held-out split.

Uses deterministic checks derived from the reference answer, so no judge model
is involved. Runs on the same GPU immediately after training to avoid idle time.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from conflict_research.rl_reward import score

ABSTAIN = {"uncertainty"}


def expected(item: dict[str, Any]) -> dict[str, Any]:
    answer = item["messages"][2]["content"]
    dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", answer)
    publisher = None
    for line in answer.splitlines():
        for marker in ("Source:", "Reported by", "Recorded by", "comes from", "Attribute it:"):
            if marker in line:
                publisher = line.split(marker, 1)[1].strip().split(".")[0].strip()
                break
        if publisher:
            break
    return {
        "abstain": item["task"] in ABSTAIN,
        "publisher": publisher,
        "date": dates[0] if dates else None,
        "hedge": ("not independently verified" in answer.lower() or "source_reported" in answer.lower()),
    }


def generate_batch(model, tokenizer, prompts: list[str], max_new_tokens: int) -> list[str]:
    """Generate several answers at once so the GPU stays busy.

    Single-sequence generation on a 4B model is CPU-bound in the Python loop and
    leaves the 3090 underused. Batching keeps the same greedy decoding and the
    same answers, only faster.
    """
    texts = [
        tokenizer.apply_chat_template(json.loads(p), tokenize=False, add_generation_prompt=True)
        for p in prompts
    ]
    encoded = tokenizer(
        texts, return_tensors="pt", padding=True, add_special_tokens=False
    ).to(model.device)
    with torch.no_grad():
        out = model.generate(
            **encoded,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )
    width = encoded["input_ids"].shape[-1]
    return [tokenizer.decode(row[width:], skip_special_tokens=True) for row in out]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--data", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=3000)
    parser.add_argument("--max-new-tokens", type=int, default=160)
    parser.add_argument("--batch-size", type=int, default=16)
    args = parser.parse_args()

    tokenizer = AutoTokenizer.from_pretrained(args.base, use_fast=True)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4")
    base_model = AutoModelForCausalLM.from_pretrained(
        args.base, quantization_config=quant, device_map="auto",
        torch_dtype=torch.bfloat16, use_kernels=False,
    )
    base_model.eval()

    items = []
    with Path(args.data).open(encoding="utf-8") as handle:
        for line in handle:
            items.append(json.loads(line))
            if len(items) >= args.limit:
                break

    results: dict[str, dict[str, float]] = {"base": {}, "sft": {}}
    counts: dict[str, int] = {}

    for name, model in (("base", base_model), ("sft", None)):
        if model is None:
            model = PeftModel.from_pretrained(base_model, args.adapter)
            model.eval()
        totals = {"publisher": 0.0, "date": 0.0, "abstain": 0.0, "hedge": 0.0}
        n = 0
        for start in range(0, len(items), args.batch_size):
            chunk = items[start:start + args.batch_size]
            prompts = [json.dumps(item["messages"][:-1]) for item in chunk]
            answers = generate_batch(model, tokenizer, prompts, args.max_new_tokens)
            for item, raw in zip(chunk, answers):
                exp = expected(item)
                answer = raw.lower()
                if exp["abstain"]:
                    if "no records" in answer or "cannot give a count" in answer:
                        totals["abstain"] += 1
                    if re.search(r"\b\d[\d,]*\b", re.sub(r"\b(19|20)\d{2}\b", "", answer)):
                        totals["abstain"] -= 1
                else:
                    if exp["publisher"] and exp["publisher"].lower() in answer:
                        totals["publisher"] += 1
                    if exp["date"] and exp["date"] in answer:
                        totals["date"] += 1
                    if any(m in answer for m in ("reported", "source", "not verified")):
                        totals["hedge"] += 1
                n += 1
            if (start // args.batch_size) % 6 == 0:
                print(f"{name} {n}/{len(items)}", flush=True)
        results[name] = {k: round(v / max(1, n), 4) for k, v in totals.items()}
        counts[name] = n
        if name == "sft":
            break

    report = {"counts": counts, "scores": results, "limit": args.limit}
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
