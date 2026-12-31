"""GDELT event/metadata ingestion scaffold. Keep publisher article text separate."""
import requests

BASE_URL = "https://data.gdeltproject.org/"


def fetch_text_manifest(url: str, timeout: int = 30) -> str:
    if not url.startswith(BASE_URL):
        raise ValueError("Only the official GDELT data host is allowed")
    response = requests.get(url, timeout=timeout)
    response.raise_for_status()
    return response.text
