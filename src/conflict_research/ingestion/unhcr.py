"""UNHCR API scaffold; aggregate public statistics only after review."""
import requests

BASE_URL = "https://api-data.unhcr.org/api/v0"


def get_json(path: str, params: dict | None = None) -> dict:
    if path.startswith("/") or ".." in path.split("/"):
        raise ValueError("path must be a safe relative API path")
    response = requests.get(f"{BASE_URL}/{path}", params=params, timeout=30)
    response.raise_for_status()
    return response.json()
