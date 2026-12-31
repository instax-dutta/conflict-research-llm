"""GovInfo discovery scaffold; document-level rights review is mandatory."""
import os
import requests

BASE_URL = "https://api.govinfo.gov"


def search_collections(query: str, page_size: int = 10) -> dict:
    api_key = os.environ.get("GOVINFO_API_KEY")
    if not api_key:
        raise RuntimeError("Set GOVINFO_API_KEY in the environment; never commit it")
    response = requests.get(
        f"{BASE_URL}/search",
        params={"q": query, "pageSize": page_size, "api_key": api_key},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()
