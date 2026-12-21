from opensearchpy import OpenSearch

from resto_api.config import settings

os_client = OpenSearch(
    hosts=[settings.opensearch_url],
    use_ssl=False,
    verify_certs=False,
)

INDEX_NAME = "restaurants"


def ensure_index() -> None:
    """Crée l'index s'il n'existe pas."""
    if not os_client.indices.exists(index=INDEX_NAME):
        os_client.indices.create(index=INDEX_NAME, body={
            "settings": {"number_of_shards": 1, "number_of_replicas": 0},
            "mappings": {
                "properties": {
                    "name": {"type": "text", "analyzer": "standard"},
                    "address": {"type": "text", "analyzer": "standard"},
                    "menu_items": {"type": "text", "analyzer": "standard"},
                }
            }
        })


def index_restaurant(restaurant_id: int, name: str, address: str, menu_items: list[str]) -> None:
    """Indexe ou met à jour un restaurant."""
    os_client.index(index=INDEX_NAME, id=str(restaurant_id), body={
        "name": name,
        "address": address,
        "menu_items": " ".join(menu_items),
    })


def search_restaurants(query: str) -> list[dict]:
    """Recherche des restaurants par texte."""
    result = os_client.search(index=INDEX_NAME, body={
        "query": {
            "multi_match": {
                "query": query,
                "fields": ["name^2", "address", "menu_items"],
                "fuzziness": "AUTO",
            }
        }
    })
    return [
        {"id": int(hit["_id"]), "score": hit["_score"], **hit["_source"]}
        for hit in result["hits"]["hits"]
    ]
