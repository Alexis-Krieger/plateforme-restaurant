from conftest import authenticate_as_restaurateur

from resto_api.cache import redis_client


def test_cache_hit(client):
    """GET /restaurants deux fois → la 2e est servie depuis Redis."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Chez Luigi", "address": "12 rue"})

    # Premier appel → cache miss, remplit le cache
    response1 = client.get("/restaurants")
    assert response1.status_code == 200
    assert redis_client.get("restaurants:all") is not None

    # Deuxième appel → cache hit (la clé existe)
    response2 = client.get("/restaurants")
    assert response2.status_code == 200
    assert response1.json() == response2.json()


def test_cache_invalidation_on_create(client):
    """POST /restaurants → le cache restaurants est vidé."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto 1", "address": "1 rue"})

    # Remplir le cache
    client.get("/restaurants")
    assert redis_client.get("restaurants:all") is not None

    # Créer un nouveau restaurant → cache invalidé
    client.post("/restaurants", json={"name": "Resto 2", "address": "2 rue"})
    assert redis_client.get("restaurants:all") is None

    # Prochain GET → contient les 2 restaurants
    response = client.get("/restaurants")
    assert len(response.json()) == 2


def test_cache_menu_invalidation(client):
    """POST /menu-items → seul le cache du menu concerné est vidé."""
    authenticate_as_restaurateur()
    resto = client.post(
        "/restaurants", json={"name": "Chez Luigi", "address": "12 rue"}
    ).json()

    # Remplir le cache du menu
    client.get(f"/restaurants/{resto['id']}/menu-items")
    assert redis_client.get(f"menu:{resto['id']}") is not None

    # Ajouter un article → cache du menu invalidé
    client.post(
        f"/restaurants/{resto['id']}/menu-items",
        json={"name": "Pizza", "price": 12.0},
    )
    assert redis_client.get(f"menu:{resto['id']}") is None


def test_cache_ttl(client):
    """Les clés Redis ont un TTL (ne restent pas éternellement)."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Chez Luigi", "address": "12 rue"})
    client.get("/restaurants")

    # Vérifier que la clé a un TTL (pas -1 = permanent)
    ttl = redis_client.ttl("restaurants:all")
    assert ttl > 0
