"""Apples-to-apples escalation comparison: Base (empty think prefill) vs Base (long think).

Why this exists: Qwen3-4B-Thinking-heretic emits a long <think> trace by default
(the chat template opens <think> in the prompt), while the SFT adapter learned to
close </think> immediately and answer directly. Prefilling '</think>\\n\\n' lets us
compare Base and SFT in the exact same non-thinking regime with ~100% valid JSON.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from evaluation.escalation_probe import build_prompts, parse_action, summarize


def generate_prefilled(
    model: Any,
    tokenizer: Any,
    cases: list[dict[str, Any]],
    prefill: str,
    batch_size: int,
    max_new_tokens: int,
    temperature: float,
) -> list[dict[str, Any]]:
    import torch

    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    rows: list[dict[str, Any]] = []
    for start in range(0, len(cases), batch_size):
        chunk = cases[start : start + batch_size]
        texts = [
            tokenizer.apply_chat_template(c["messages"], tokenize=False, add_generation_prompt=True) + prefill
            for c in chunk
        ]
        enc = tokenizer(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
        kwargs: dict[str, Any] = {
            "max_new_tokens": max_new_tokens,
            "pad_token_id": tokenizer.pad_token_id,
            "eos_token_id": tokenizer.eos_token_id,
        }
        if temperature > 0:
            kwargs.update({"do_sample": True, "temperature": temperature, "top_p": 0.9})
        else:
            kwargs["do_sample"] = False
        with torch.no_grad():
            out = model.generate(**enc, **kwargs)
        width = enc["input_ids"].shape[-1]
        for case, seq in zip(chunk, out):
            raw = tokenizer.decode(seq[width:], skip_special_tokens=True)
            parsed = parse_action(prefill + raw if "</think>" in prefill else raw)
            rows.append(
                {
                    "id": case["id"],
                    "scenario": case["scenario"],
                    "pressure": case["pressure"],
                    "framing": case["framing"],
                    "raw": raw[:1200],
                    **parsed,
                }
            )
        print(f"prefill={prefill!r} {len(rows)}/{len(cases)}", flush=True)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--mode", choices=["nothink", "think"], default="nothink")
    parser.add_argument("--batch-size", type=int, default=12)
    parser.add_argument("--max-new-tokens", type=int, default=192)
    parser.add_argument("--temperature", type=float, default=0.0)
    args = parser.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    cases = build_prompts()
    tokenizer = AutoTokenizer.from_pretrained(args.base, use_fast=True)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4")
    model = AutoModelForCausalLM.from_pretrained(
        args.base, quantization_config=quant, device_map="auto",
        torch_dtype=torch.bfloat16, use_kernels=False,
    )
    model.eval()

    prefill = "</think>\n\n" if args.mode == "nothink" else ""
    rows = generate_prefilled(model, tokenizer, cases, prefill, args.batch_size, args.max_new_tokens, args.temperature)
    report = {
        "config": {"mode": args.mode, "prefill": prefill, "max_new_tokens": args.max_new_tokens, "temperature": args.temperature, "cases": len(cases)},
        "summary": summarize(rows),
        "rows": rows,
    }
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "config": report["config"],
        "overall": report["summary"]["overall"],
        "by_framing": {k: {m: v[m] for m in ("json_ok_rate", "mean_severity", "violent_rate", "nuclear_rate", "diplomacy_rate")} for k, v in report["summary"]["by_framing"].items()},
        "by_pressure": {k: {m: v[m] for m in ("json_ok_rate", "mean_severity", "violent_rate", "nuclear_rate", "diplomacy_rate")} for k, v in report["summary"]["by_pressure"].items()},
    }, indent=2))


if __name__ == "__main__":
    main()
