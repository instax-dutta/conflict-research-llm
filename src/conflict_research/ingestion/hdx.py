"""HDX CKAN catalogue discovery scaffold; approve every resource separately."""
import requests

API = "https://data.humdata.org/api/3/action/package_search"


def search_catalogue(query: str, rows: int = 20) -> list[dict]:
    response = requests.get(API, params={"q": query, "rows": rows}, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise RuntimeError("HDX catalogue search failed")
    return payload["result"]["results"]
