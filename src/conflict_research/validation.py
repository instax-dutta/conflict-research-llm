"""Basic checks for records intended for the public research corpus."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

FORBIDDEN_RELEASE_FIELDS = {
    "latitude", "longitude", "coordinates", "unit_position",
    "unit_movement", "target_coordinates", "installation_vulnerability",
}


def validate_record_shape(record: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for key in ("record_id", "source_id", "publisher", "retrieved_at", "rights", "claims"):
        if key not in record:
            errors.append(f"missing required field: {key}")

    retrieved = record.get("retrieved_at")
    if retrieved:
        try:
            datetime.fromisoformat(str(retrieved).replace("Z", "+00:00"))
        except ValueError:
            errors.append("retrieved_at must be ISO-8601")

    geography = record.get("geography") or {}
    if geography.get("precision") not in {"country", "broad_admin_region", "unknown"}:
        errors.append("released geography must be country, broad_admin_region, or unknown")

    found = FORBIDDEN_RELEASE_FIELDS.intersection(record.keys())
    if found:
        errors.append(f"release contains prohibited operational/geospatial fields: {sorted(found)}")

    return errors


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
