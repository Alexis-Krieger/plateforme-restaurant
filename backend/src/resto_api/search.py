"""Recherche full-text via OpenSearch (Phase 11).

OpenSearch = moteur de recherche (fork d'Elasticsearch). PostgreSQL sait chercher du texte,
mais OpenSearch est optimisé pour ça : recherche floue (fautes de frappe), pondération des champs,
scoring par pertinence. C'est un index secondaire — la source de vérité reste PostgreSQL.

Architecture : PostgreSQL (écriture) → OpenSearch (lecture recherche). Si l'index est désynchronisé,
reindex.py le reconstruit depuis PostgreSQL.
"""

from opensearchpy import OpenSearch

from resto_api.config import settings

# Client HTTP vers OpenSearch — un seul pour toute l'app
os_client = OpenSearch(
    hosts=[settings.opensearch_url],
    use_ssl=False,
    verify_certs=False,
)

INDEX_NAME = "restaurants"


def ensure_index() -> None:
    """Crée l'index s'il n'existe pas (idempotent).

    number_of_shards=1 : un seul fragment (suffisant en dev, à augmenter en prod)
    number_of_replicas=0 : pas de copie (en prod, au moins 1 pour la résilience)
    analyzer "standard" : découpe le texte en mots, met en minuscules, retire la ponctuation
    """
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
    """Indexe ou met à jour un restaurant (upsert par id)."""
    os_client.index(index=INDEX_NAME, id=str(restaurant_id), body={
        "name": name,
        "address": address,
        "menu_items": " ".join(menu_items),
    })


def search_restaurants(query: str) -> list[dict]:
    """Recherche des restaurants par texte.

    multi_match cherche dans plusieurs champs à la fois.
    name^2 = le nom pèse 2× plus que les autres champs dans le score.
    fuzziness="AUTO" = tolère les fautes de frappe (1 lettre pour les mots courts, 2 pour les longs).
    """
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
