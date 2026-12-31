"""Validate JSONL records before training or release."""
import json
from pathlib import Path
from typing import Iterator

from conflict_research.validation import validate_record_shape


def read_jsonl(path: str | Path) -> Iterator[dict]:
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON") from exc
            errors = validate_record_shape(record)
            if errors:
                raise ValueError(f"{path}:{line_number}: {'; '.join(errors)}")
            yield record
