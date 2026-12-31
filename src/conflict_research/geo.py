"""Build geographic indexes for the published corpus.

Publishes what the corpus actually contains per country and per admin region,
with ISO 3166 codes where the name resolves, so the dataset can be joined,
cited and found by place rather than only by source.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

# Names that appear in GDELT, UCDP and COW but do not resolve directly.
ALIASES = {
    "united states": "USA",
    "united states of america": "USA",
    "usa": "USA",
    "uk": "GBR",
    "united kingdom": "GBR",
    "russia": "RUS",
    "south korea": "KOR",
    "korea, republic of": "KOR",
    "north korea": "PRK",
    "korea, democratic people's republic of": "PRK",
    "iran": "IRN",
    "syria": "SYR",
    "vietnam": "VNM",
    "laos": "LAO",
    "bolivia": "BOL",
    "venezuela": "VEN",
    "tanzania": "TZA",
    "moldova": "MDA",
    "taiwan": "TWN",
    "palestine": "PSE",
    "west bank": "PSE",
    "gaza": "PSE",
    "kosovo": "XKX",
    "czech republic": "CZE",
    "czechia": "CZE",
    "ivory coast": "CIV",
    "cote d'ivoire": "CIV",
    "burma": "MMR",
    "myanmar": "MMR",
    "cape verde": "CPV",
    "swaziland": "SWZ",
    "eswatini": "SWZ",
    "east timor": "TLS",
    "timor-leste": "TLS",
    "macedonia": "MKD",
    "north macedonia": "MKD",
    "democratic republic of the congo": "COD",
    "congo": "COG",
    "republic of the congo": "COG",
    "syrian arab republic": "SYR",
    "russian federation": "RUS",
    "vatican city": "VAT",
    "hong kong": "HKG",
    "macau": "MAC",
    "greenland": "GRL",
    "puerto rico": "PRI",
    "western sahara": "ESH",
    "somaliland": "SOM",
    "turkey": "TUR",
    "turkiye": "TUR",
    "dr congo": "COD",
    "democratic republic of congo": "COD",
    "bosnia herzegovina": "BIH",
    "brunei": "BRN",
    "brunei darussalam": "BRN",
    "gaza strip": "PSE",
    "reunion": "REU",
    "virgin islands": "VIR",
    "yemen": "YEM",
    "st lucia": "LCA",
    "st vincent and the grenadines": "VCT",
    "antigua and barbuda": "ATG",
    "st kitts and nevis": "KNA",
    "sao tome and principe": "STP",
    "micronesia": "FSM",
    "cape verde islands": "CPV",
}

# Values that are not countries at all and must never be given a code.
NON_COUNTRIES = {
    "oceans", "the", "indian ocean", "atlantic ocean", "pacific ocean",
    "republic of", "unknown", "high seas", "international waters",
}


def iso_codes() -> dict[str, tuple[str, str]]:
    """Map lowercase country name to (alpha-2, alpha-3)."""
    import pycountry

    mapping: dict[str, tuple[str, str]] = {}
    for country in pycountry.countries:
        names = {country.name}
        for attr in ("official_name", "common_name"):
            value = getattr(country, attr, None)
            if value:
                names.add(value)
        for name in names:
            mapping.setdefault(name.lower().strip(), (country.alpha_2, country.alpha_3))
    return mapping


def _variants(name: str) -> list[str]:
    """Candidate lookups: the name, then without a trailing parenthetical, then de-hyphenated."""
    base = (name or "").strip().lower()
    out = [base]
    if "(" in base:
        out.append(base.split("(", 1)[0].strip())
    out.append(base.replace("-", " ").strip())
    if "(" in base:
        out.append(base.split("(", 1)[0].replace("-", " ").strip())
    seen, ordered = set(), []
    for item in out:
        if item and item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered


def resolve(name: str, codes: dict[str, tuple[str, str]]) -> tuple[str, str]:
    """Return (alpha-2, alpha-3), falling back to aliases, then to blanks."""
    by_alpha3 = {a3: a2 for a2, a3 in codes.values()}
    for variant in _variants(name):
        if variant in NON_COUNTRIES:
            return "", ""
        if variant in codes:
            return codes[variant]
        alias = ALIASES.get(variant)
        if alias:
            return by_alpha3.get(alias, ""), alias
    return "", ""


def build(workdir: Path, out_dir: Path) -> dict[str, Any]:
    codes = iso_codes()
    per_country = defaultdict(lambda: {"records": 0, "min_year": None, "max_year": None, "sources": set()})
    per_region = defaultdict(int)

    corpus = workdir / "corpus" / "corpus.jsonl"
    if not corpus.exists():
        raise FileNotFoundError(corpus)

    for line in corpus.open(encoding="utf-8"):
        record = json.loads(line)
        geo = record.get("geography") or {}
        country = geo.get("country")
        if not country:
            continue
        row = per_country[country]
        row["records"] += 1
        row["sources"].add(record["source_id"])
        year = (record.get("event_date") or "")[:4]
        if year.isdigit():
            year = int(year)
            if row["min_year"] is None or year < row["min_year"]:
                row["min_year"] = year
            if row["max_year"] is None or year > row["max_year"]:
                row["max_year"] = year
        region = geo.get("admin_region")
        if region:
            per_region[(country, region)] += 1

    out_dir.mkdir(parents=True, exist_ok=True)

    countries_rows = []
    for name, row in sorted(per_country.items(), key=lambda kv: -kv[1]["records"]):
        a2, a3 = resolve(name, codes)
        countries_rows.append(
            {
                "country": name,
                "iso2": a2,
                "iso3": a3,
                "records": row["records"],
                "first_year": row["min_year"] or "",
                "last_year": row["max_year"] or "",
                "sources": "|".join(sorted(row["sources"])),
            }
        )
    with (out_dir / "countries.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(countries_rows[0]))
        writer.writeheader()
        writer.writerows(countries_rows)

    regions_rows = [
        {"country": c, "admin_region": r, "records": n}
        for (c, r), n in sorted(per_region.items(), key=lambda kv: -kv[1])
    ]
    with (out_dir / "admin_regions.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["country", "admin_region", "records"])
        writer.writeheader()
        writer.writerows(regions_rows)

    unmatched = [r["country"] for r in countries_rows if not r["iso3"]]
    coverage = {
        "countries": len(countries_rows),
        "countries_with_iso3": len(countries_rows) - len(unmatched),
        "admin_regions": len(regions_rows),
        "unmatched_country_names": unmatched[:50],
        "unmatched_count": len(unmatched),
        "top_20": [
            {"country": r["country"], "iso3": r["iso3"], "records": r["records"]}
            for r in countries_rows[:20]
        ],
    }
    (out_dir / "coverage.json").write_text(json.dumps(coverage, indent=2) + "\n", encoding="utf-8")
    return coverage


def main() -> int:
    parser = argparse.ArgumentParser(description="Build geographic indexes for the corpus")
    parser.add_argument("--workdir", default="data")
    parser.add_argument("--out", default="release/geo")
    args = parser.parse_args()
    coverage = build(Path(args.workdir), Path(args.out))
    print(json.dumps({k: coverage[k] for k in ("countries", "countries_with_iso3", "admin_regions", "unmatched_count")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
