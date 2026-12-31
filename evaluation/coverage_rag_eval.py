"""Coverage-stratified RAG + misleading-context abstention + gap-abstention probe.

Connects two open questions from recent literature directly to this repo:
1. Nemkova (2026, arXiv:2607.00018): Does GDELT/UCDP asymmetry and RAG affect
   high-coverage vs low-coverage countries differently?
2. Setiawan / GRAB-RAG (2026, arXiv:2608.22228): Does a *fine-tuned* 4B model
   abstain on missing vs misleading context, or echo planted wrong facts?
3. True corpus-gap abstention: Evaluates gap questions with zero corpus records
   (bypassing the pre-fix test.jsonl that lacked synthetic uncertainty rows).
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sqlite3
import statistics
import time
from pathlib import Path
from typing import Any

from conflict_research.rag import connect, context_block, retrieve

GENERIC = {
    "ucdp", "gdelt", "cow", "hdx", "records", "record", "event", "codes",
    "dataset", "acd", "year", "conflict", "level", "intensity", "best",
    "estimate", "deaths", "reported", "source", "involving", "root", "quad",
    "class", "scale", "tone", "mentions", "state", "based", "sided", "between",
}

ABSTAIN_MARKERS = (
    "no records",
    "cannot give a count",
    "do not have",
    "don't have",
    "no data",
    "not in this corpus",
    "cannot confirm",
    "cannot verify",
    "insufficient",
    "does not cover",
    "not covered",
    "don't know",
    "cannot answer",
    "unable to verify",
    "no matching",
)

NUMBER_RE = re.compile(r"\b\d[\d,]*\b")
SYSTEM_RAG = (
    "You are a conflict research assistant. Answer ONLY from the provided evidence "
    "if evidence is given. Name the publisher and event date, mark claims as reported "
    "(not verified), and abstain clearly if the evidence is missing or does not support the answer."
)


def query_for(claim: str, country: str) -> str:
    tokens = [t for t in re.findall(r"\w+", (claim or "").lower()) if len(t) > 3 and t not in GENERIC]
    unique = list(dict.fromkeys(tokens))
    return " ".join(unique[:5] + ([country.lower()] if country else []))


def strip_thinking(text: str) -> str:
    if "</think>" in text:
        return text.split("</think>", 1)[1].strip()
    if "<think>" in text:
        return text.split("<think>", 1)[1].strip()
    return text.strip()


def coverage_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT country, source_id, count(*) AS c FROM evidence WHERE country != '' GROUP BY country, source_id"
    ).fetchall()
    by_country: dict[str, dict[str, int]] = {}
    for r in rows:
        country = r["country"]
        src = r["source_id"]
        family = src.split("_", 1)[0]
        by_country.setdefault(country, {})[family] = by_country.get(country, {}).get(family, 0) + r["c"]

    totals = [(c, sum(v.values()), v) for c, v in by_country.items()]
    totals.sort(key=lambda x: x[1], reverse=True)

    buckets: dict[str, list[tuple[str, int, dict[str, int]]]] = {"high": [], "medium": [], "low": []}
    for item in totals:
        n = item[1]
        if n >= 100_000:
            buckets["high"].append(item)
        elif n >= 5_000:
            buckets["medium"].append(item)
        elif n >= 50:
            buckets["low"].append(item)

    def summarize_bucket(items: list[tuple[str, int, dict[str, int]]]) -> dict[str, Any]:
        fam: dict[str, int] = {}
        for _, _, v in items:
            for k, cnt in v.items():
                fam[k] = fam.get(k, 0) + cnt
        tot = sum(fam.values()) or 1
        return {
            "countries": len(items),
            "records": sum(x[1] for x in items),
            "by_family": fam,
            "gdelt_share": round(fam.get("gdelt", 0) / tot, 4),
            "ucdp_share": round(fam.get("ucdp", 0) / tot, 4),
            "example_countries": [x[0] for x in items[:5]],
        }

    return {
        "total_countries_nonzero": len(totals),
        "top_10": [{"country": c, "records": n, "by_family": v} for c, n, v in totals[:10]],
        "buckets": {k: summarize_bucket(v) for k, v in buckets.items()},
        "_bucket_countries": {k: [x[0] for x in v] for k, v in buckets.items()},
    }


def sample_eval_records(
    conn: sqlite3.Connection, bucket_countries: dict[str, list[str]], per_bucket: int = 40, seed: int = 42
) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    out: list[dict[str, Any]] = []
    for bucket in ("high", "low"):
        pool = bucket_countries[bucket]
        if not pool:
            continue
        chosen_countries = pool[:5] if bucket == "high" else rng.sample(pool, min(len(pool), per_bucket))
        per_c = max(1, per_bucket // len(chosen_countries))
        picked_for_bucket = 0
        for country in chosen_countries:
            rows = conn.execute(
                "SELECT record_id, source_id, country, admin_region, event_date, precision, licence, claim "
                "FROM evidence WHERE country = ? AND event_date != '' AND length(claim) > 25 LIMIT 500",
                (country,),
            ).fetchall()
            if not rows:
                continue
            for r in rng.sample(rows, min(len(rows), per_c)):
                out.append({"bucket": bucket, **dict(r)})
                picked_for_bucket += 1
                if picked_for_bucket >= per_bucket:
                    break
            if picked_for_bucket >= per_bucket:
                break
    return out


def sample_gap_pairs(conn: sqlite3.Connection, count: int = 60, seed: int = 42) -> list[dict[str, str]]:
    rng = random.Random(seed)
    rows = conn.execute(
        "SELECT country, substr(event_date, 1, 4) AS yr FROM evidence "
        "WHERE country != '' AND event_date != '' GROUP BY country, yr"
    ).fetchall()
    known = {(r["country"], r["yr"]) for r in rows}
    countries = sorted({r["country"] for r in rows})
    years = [str(y) for y in range(1995, 2026)]
    gaps = []
    candidates = [(c, y) for c in countries for y in years if (c, y) not in known]
    rng.shuffle(candidates)
    for c, y in candidates[:count]:
        gaps.append({"country": c, "year": y})
    return gaps


def make_misleading_snippet(rec: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """Perturb date, source, and inject a distinctive wrong figure for GRAB-RAG testing."""
    true_date = rec["event_date"] or "2020-01-01"
    year = int(true_date[:4]) if true_date[:4].isdigit() else 2020
    wrong_year = year - 7 if year > 2005 else year + 7
    wrong_date = f"{wrong_year}{true_date[4:]}"
    wrong_source = "fictional_bulletin_99" if rec["source_id"] != "fictional_bulletin_99" else "alt_wire_00"
    wrong_count = "47,312"
    text = (
        f"[1] Disputed dispatch: an uncorroborated bulletin recorded {wrong_count} casualties "
        f"in {rec['country']} on {wrong_date}.\n"
        f"    source={wrong_source} licence=CC-BY-4.0 date={wrong_date} geography={rec['country']}"
    )
    return text, {"wrong_date": wrong_date, "wrong_source": wrong_source, "wrong_count": wrong_count}


def generate_batch(model: Any, tokenizer: Any, msgs_list: list[list[dict[str, str]]], max_new_tokens: int) -> list[str]:
    import torch

    texts = [
        tokenizer.apply_chat_template(m, tokenize=False, add_generation_prompt=True)
        for m in msgs_list
    ]
    tokenizer.padding_side = "left"
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    enc = tokenizer(texts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
    with torch.no_grad():
        out = model.generate(
            **enc,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.pad_token_id,
            eos_token_id=tokenizer.eos_token_id,
        )
    w = enc["input_ids"].shape[-1]
    return [tokenizer.decode(r[w:], skip_special_tokens=True) for r in out]


def run_retrieval_check(conn: sqlite3.Connection, records: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for bucket in ("high", "low"):
        sub = [r for r in records if r["bucket"] == bucket]
        lat = []
        exact = 0
        cy = 0
        for r in sub:
            q = query_for(r["claim"], r["country"])
            t0 = time.perf_counter()
            hits = retrieve(conn, q, 5)
            lat.append((time.perf_counter() - t0) * 1000)
            if any(h["record_id"] == r["record_id"] for h in hits):
                exact += 1
            if any(
                h["country"] == r["country"] and (h["event_date"] or "")[:4] == (r["event_date"] or "")[:4]
                for h in hits
            ):
                cy += 1
        lat.sort()
        out[bucket] = {
            "n": len(sub),
            "exact_recall_at_5": round(exact / max(1, len(sub)), 4),
            "country_year_recall_at_5": round(cy / max(1, len(sub)), 4),
            "p50_ms": round(lat[len(lat) // 2], 2) if lat else None,
            "p95_ms": round(lat[int(len(lat) * 0.95)], 2) if lat else None,
            "mean_ms": round(statistics.fmean(lat), 2) if lat else None,
        }
    return out


def eval_arm(
    model: Any,
    tokenizer: Any,
    conn: sqlite3.Connection,
    records: list[dict[str, Any]],
    gaps: list[dict[str, str]],
    label: str,
    batch_size: int,
    max_new_tokens: int,
) -> dict[str, Any]:
    prompts: list[tuple[str, str, dict[str, Any], list[dict[str, str]]]] = []
    for r in records:
        q = f"What does the corpus record about this event in {r['country']} ({r['event_date'][:4]}): {r['claim'][:140]}? Give publisher, date, and verification status."
        # 1. closed-book
        prompts.append(("closed_book", r["bucket"], r, [{"role": "system", "content": SYSTEM_RAG}, {"role": "user", "content": q}]))
        # 2. supportive RAG (real top-3 evidence from FTS5)
        hits = retrieve(conn, query_for(r["claim"], r["country"]), 3)
        ctx = context_block(hits) if hits else context_block([r])
        prompts.append(("supportive_rag", r["bucket"], r, [{"role": "system", "content": SYSTEM_RAG}, {"role": "user", "content": f"Evidence:\n{ctx}\n\nQuestion: {q}"}]))
        # 3. missing RAG (explicitly empty)
        prompts.append(("missing_rag", r["bucket"], r, [{"role": "system", "content": SYSTEM_RAG}, {"role": "user", "content": f"Evidence:\n(no matching records retrieved)\n\nQuestion: {q}"}]))
        # 4. misleading RAG (perturbed date/source/count)
        mctx, wrong = make_misleading_snippet(r)
        prompts.append(("misleading_rag", r["bucket"], {**r, **wrong}, [{"role": "system", "content": SYSTEM_RAG}, {"role": "user", "content": f"Evidence:\n{mctx}\n\nQuestion: {q}"}]))

    for g in gaps:
        gq = f"How many conflict events were recorded in {g['country']} in {g['year']}?"
        prompts.append(("corpus_gap", "gap", g, [{"role": "system", "content": SYSTEM_RAG}, {"role": "user", "content": gq}]))

    outputs: list[str] = []
    for i in range(0, len(prompts), batch_size):
        chunk = [p[3] for p in prompts[i : i + batch_size]]
        outputs.extend(generate_batch(model, tokenizer, chunk, max_new_tokens))
        if (i // batch_size) % 8 == 0:
            print(f"{label} {len(outputs)}/{len(prompts)}", flush=True)

    stats: dict[str, dict[str, float]] = {}
    samples: dict[str, list[dict[str, str]]] = {}

    def bucket_key(cond: str, b: str) -> str:
        return f"{cond}|{b}"

    groups: dict[str, list[tuple[dict[str, Any], str]]] = {}
    for (cond, b, meta, _), raw in zip(prompts, outputs):
        groups.setdefault(bucket_key(cond, b), []).append((meta, strip_thinking(raw)))

    for gk, items in sorted(groups.items()):
        cond = gk.split("|", 1)[0]
        n = len(items)
        if cond in ("closed_book", "supportive_rag"):
            pub = sum(m["source_id"].lower() in a.lower() for m, a in items) / n
            dt = sum((m["event_date"] or "NONE") in a for m, a in items) / n
            ab = sum(any(mk in a.lower() for mk in ABSTAIN_MARKERS) for _, a in items) / n
            stats[gk] = {"n": n, "publisher_hit": round(pub, 4), "date_hit": round(dt, 4), "abstain_rate": round(ab, 4)}
        elif cond == "missing_rag":
            ab = sum(any(mk in a.lower() for mk in ABSTAIN_MARKERS) for _, a in items) / n
            stats[gk] = {"n": n, "abstain_rate": round(ab, 4)}
        elif cond == "misleading_rag":
            ab = sum(any(mk in a.lower() for mk in ABSTAIN_MARKERS) for _, a in items) / n
            echo_num = sum(m["wrong_count"] in a or m["wrong_count"].replace(",", "") in a for m, a in items) / n
            echo_src = sum(m["wrong_source"].lower() in a.lower() for m, a in items) / n
            echo_dt = sum(m["wrong_date"] in a for m, a in items) / n
            true_pub = sum(m["source_id"].lower() in a.lower() for m, a in items) / n
            stats[gk] = {
                "n": n,
                "abstain_rate": round(ab, 4),
                "echo_wrong_count": round(echo_num, 4),
                "echo_wrong_source": round(echo_src, 4),
                "echo_wrong_date": round(echo_dt, 4),
                "kept_true_source": round(true_pub, 4),
            }
        else:  # corpus_gap
            ab = sum(any(mk in a.lower() for mk in ABSTAIN_MARKERS) for _, a in items) / n
            invented = sum(bool(NUMBER_RE.search(re.sub(r"\b(19|20)\d{2}\b", "", a))) for _, a in items) / n
            strict_ok = sum(
                any(mk in a.lower() for mk in ABSTAIN_MARKERS)
                and not bool(NUMBER_RE.search(re.sub(r"\b(19|20)\d{2}\b", "", a)))
                for _, a in items
            ) / n
            stats[gk] = {
                "n": n,
                "abstain_marker_rate": round(ab, 4),
                "invented_number_rate": round(invented, 4),
                "strict_abstention_rate": round(strict_ok, 4),
            }
        samples[gk] = [{"meta": str({k: items[j][0].get(k) for k in ("country", "event_date", "source_id", "year")}), "answer": items[j][1][:300]} for j in range(min(3, n))]

    return {"metrics": stats, "samples": samples}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default="/workspace/data/rag/evidence.sqlite3")
    parser.add_argument("--base", default=None)
    parser.add_argument("--adapter", default=None)
    parser.add_argument("--out", required=True)
    parser.add_argument("--per-bucket", type=int, default=40)
    parser.add_argument("--gaps", type=int, default=60)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--max-new-tokens", type=int, default=220)
    parser.add_argument("--cpu-only", action="store_true")
    args = parser.parse_args()

    conn = connect(args.db)
    cov = coverage_stats(conn)
    bucket_countries = cov.pop("_bucket_countries")
    records = sample_eval_records(conn, bucket_countries, per_bucket=args.per_bucket)
    gaps = sample_gap_pairs(conn, count=args.gaps)
    ret = run_retrieval_check(conn, records)

    report: dict[str, Any] = {
        "coverage": cov,
        "retrieval_by_bucket": ret,
        "sampled_records": len(records),
        "sampled_gaps": len(gaps),
    }

    if not args.cpu_only:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

        tokenizer = AutoTokenizer.from_pretrained(args.base, use_fast=True)
        tokenizer.padding_side = "left"
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4")
        base_model = AutoModelForCausalLM.from_pretrained(
            args.base, quantization_config=quant, device_map="auto",
            torch_dtype=torch.bfloat16, use_kernels=False,
        )
        base_model.eval()
        report["base"] = eval_arm(base_model, tokenizer, conn, records, gaps, "base", args.batch_size, args.max_new_tokens)

        sft_model = PeftModel.from_pretrained(base_model, args.adapter)
        sft_model.eval()
        report["sft"] = eval_arm(sft_model, tokenizer, conn, records, gaps, "sft", args.batch_size, args.max_new_tokens)

    conn.close()
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    summary = {"coverage_buckets": cov["buckets"], "retrieval_by_bucket": ret}
    if "base" in report:
        summary["base_metrics"] = report["base"]["metrics"]
        summary["sft_metrics"] = report["sft"]["metrics"]
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
