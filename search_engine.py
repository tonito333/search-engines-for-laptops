"""Search and ingestion utilities for the laptops search app."""

import json
import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, TypedDict

from elasticsearch import Elasticsearch, helpers
from elasticsearch.helpers import BulkIndexError

ES_URL: str = "http://localhost:9200"
ES_USER: str = "elastic"
ES_PASS: str = "OaTRm1XUHmLtsd_Z9VAv"

INDEX_NAME: str = "laptops"

es: Elasticsearch = Elasticsearch([ES_URL], basic_auth=(ES_USER, ES_PASS))

BASE_DIR: Path = Path(__file__).resolve().parent

SCRAPERS: Dict[str, Path] = {
    "newegg": BASE_DIR / "newegg_scraper" / "data",
    "laptopsdirect": BASE_DIR / "laptopsdirect_scraper" / "data",
    "technopolis": BASE_DIR / "technopolis_scraper" / "data",
}


class SearchResult(TypedDict, total=False):
    # Public shape returned to the Frontend.
    name: str
    price_site: Optional[str]
    price: Optional[float]
    link: str
    image: str
    source: str


def get_latest_json(data_dir: Path) -> Optional[Path]:
    """Return the newest JSON file from a data directory, or None if missing."""
    files: List[Path] = sorted(
        data_dir.glob("*.json"),
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )
    return files[0] if files else None


def _build_es_query(
    *,
    query: str = "",
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    source: Optional[str] = None,
    model: Optional[str] = None,
    page: int = 1,
    per_page: int = 24,
    sort: str = "",
) -> Dict[str, Any]:
    """Compose an Elasticsearch DSL body based on filters and pagination."""
    must: List[Dict[str, Any]] = []
    filters: List[Dict[str, Any]] = []

    if query:
        normalized_query = query.replace(" ", "")
        must.append(
            {
                "bool": {
                    "should": [
                        {"match_phrase": {"name": query}},
                        {"wildcard": {"name": f"*{normalized_query.lower()}*"}},
                    ],
                    "minimum_should_match": 1,
                }
            }
        )

    price_range: Dict[str, Any] = {}
    if min_price is not None:
        price_range["gte"] = min_price
    if max_price is not None:
        price_range["lte"] = max_price
    if price_range:
        filters.append({"range": {"price": price_range}})

    if source:
        filters.append({"term": {"source": source}})

    if model:
        filters.append({"wildcard": {"name": f"*{model.lower()}*"}})

    sort_clause: List[Any]
    if sort == "price_asc":
        sort_clause = [{"price": {"order": "asc"}}]
    elif sort == "price_desc":
        sort_clause = [{"price": {"order": "desc"}}]
    else:
        sort_clause = ["_score"]

    return {
        "query": {
            "bool": {
                # use match_all only if nothing in must
                "must": must if any(must) else {"match_all": {}},
                "filter": filters,
            }
        },
        "from": max(0, (max(1, page) - 1) * per_page),
        "size": per_page,
        "sort": sort_clause,
    }


def search_laptops(
    *,
    query: str = "",
    min_price: Optional[float] = None,
    max_price: Optional[float] = None,
    sort: str = "",
    source: Optional[str] = None,
    model: Optional[str] = None,
    page: int = 1,
    per_page: int = 24,
) -> Dict[str, Any]:
    """Search laptops in Elasticsearch and return a serializable payload."""
    body: Dict[str, Any] = _build_es_query(
        query=query,
        min_price=min_price,
        max_price=max_price,
        source=source,
        model=model,
        page=page,
        per_page=per_page,
        sort=sort,
    )

    resp: Dict[str, Any] = es.search(index=INDEX_NAME, body=body)
    hits: List[Dict[str, Any]] = resp.get("hits", {}).get("hits", [])
    total_hits: int = int(resp.get("hits", {}).get("total", {}).get("value", 0))

    results: List[SearchResult] = [
        {
            "name": h.get("_source", {}).get("name", "N/A"),
            "price_site": h.get("_source", {}).get("price_site"),
            "price": h.get("_source", {}).get("price"),
            "link": h.get("_source", {}).get("link", "#"),
            "image": h.get("_source", {}).get("image", ""),
            "source": h.get("_source", {}).get("source", ""),
        }
        for h in hits
    ]

    total_pages: int = max(1, math.ceil(total_hits / per_page)) if total_hits else 1

    return {
        "results": results,
        "total_hits": total_hits,
        "total_pages": total_pages,
        "page": page if page > 0 else 1,
    }


def load_json_data(file_path: Path) -> List[Dict[str, Any]]:
    """Load a JSON array from disk."""
    with file_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def delete_index() -> None:
    """Delete the index if it exists."""
    if es.indices.exists(index=INDEX_NAME):
        es.indices.delete(index=INDEX_NAME)


def create_index() -> None:
    """Create the index with mappings/settings if it doesn't exist."""
    if es.indices.exists(index=INDEX_NAME):
        return

    index_config: Dict[str, Any] = {
        "settings": {"number_of_shards": 1, "number_of_replicas": 1},
        "mappings": {
            "properties": {
                "name": {"type": "text", "analyzer": "standard"},
                "price_site": {"type": "keyword"},
                "price": {"type": "float"},
                "link": {"type": "keyword"},
                "image": {"type": "keyword"},
                "source": {"type": "keyword"},
            }
        },
    }
    es.indices.create(index=INDEX_NAME, body=index_config)


def ingest_data(data: List[Dict[str, Any]], source: str) -> None:
    """Bulk ingest documents into the index.

    Adds/overrides the 'source' field for each document.
    """
    def _actions() -> Iterable[Dict[str, Any]]:
        # generator expression
        for item in data:
            yield {"_index": INDEX_NAME, "_source": {**item, "source": source}}

    try:
        helpers.bulk(es, _actions())
    except BulkIndexError as exc:
        print("Failed documents during bulk ingest:", len(exc.errors))


def main() -> None:
    """Create index and ingest the latest files from all scrapers."""
    delete_index()
    create_index()

    for src, folder in SCRAPERS.items():
        latest_file = get_latest_json(folder)
        if latest_file:
            data = load_json_data(latest_file)
            ingest_data(data, src)
            print(f"Заредени {len(data)} записа от {src} ({latest_file.name})")
        else:
            print(f"Няма файлове за {src}")


if __name__ == "__main__":
    main()
