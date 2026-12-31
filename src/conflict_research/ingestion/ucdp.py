"""UCDP local-file validation scaffold; does not fetch data automatically."""
from pathlib import Path


def validate_download(path: str | Path) -> Path:
    candidate = Path(path)
    if not candidate.is_file():
        raise FileNotFoundError(candidate)
    if candidate.suffix.lower() not in {".csv", ".parquet"}:
        raise ValueError("Expected a CSV or Parquet UCDP export")
    return candidate
