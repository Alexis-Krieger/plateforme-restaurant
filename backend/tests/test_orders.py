from conftest import (
    authenticate_as_client,
    authenticate_as_restaurateur,
    remove_auth,
)


# ── Helpers ─────────────────────────────────────────────────


def create_restaurant(client):
    """Crée un restaurant en tant que restaurateur."""
    authenticate_as_restaurateur()
    response = client.post(
        "/restaurants", json={"name": "Chez Luigi", "address": "12 rue de la Paix"}
    )
    return response.json()


def create_order(client, restaurant_id):
    """Crée une commande en tant que client."""
    authenticate_as_client()
    response = client.post(
        "/orders",
        json={
            "restaurant_id": restaurant_id,
            "customer_name": "Alice",
            "total": 25.00,
        },
    )
    return response.json()


# ── Restaurants ──────────────────────────────────────────────


def test_create_restaurant(client):
    """POST /restaurants avec rôle restaurateur → 201."""
    authenticate_as_restaurateur()
    response = client.post(
        "/restaurants", json={"name": "Chez Luigi", "address": "12 rue de la Paix"}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Chez Luigi"
    assert data["address"] == "12 rue de la Paix"
    assert "id" in data
    assert "created_at" in data


def test_list_restaurants(client):
    """GET /restaurants → public, pas besoin d'auth."""
    create_restaurant(client)
    remove_auth()
    response = client.get("/restaurants")
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_restaurant_not_found(client):
    """GET /restaurants/999 → 404 si le restaurant n'existe pas."""
    response = client.get("/restaurants/999")
    assert response.status_code == 404


# ── Articles du menu ─────────────────────────────────────────


def test_create_menu_item(client):
    """POST /menu-items avec rôle restaurateur → 201."""
    restaurant = create_restaurant(client)
    authenticate_as_restaurateur()
    response = client.post(
        f"/restaurants/{restaurant['id']}/menu-items",
        json={"name": "Pizza Margherita", "price": 12.50},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Pizza Margherita"
    assert data["price"] == 12.5


def test_create_menu_item_restaurant_not_found(client):
    """POST /restaurants/999/menu-items → 404 si le restaurant n'existe pas."""
    authenticate_as_restaurateur()
    response = client.post(
        "/restaurants/999/menu-items",
        json={"name": "Pizza", "price": 10.0},
    )
    assert response.status_code == 404


# ── Commandes ────────────────────────────────────────────────


def test_create_order(client):
    """POST /orders avec rôle client → 201, statut 'pending'."""
    restaurant = create_restaurant(client)
    authenticate_as_client()
    response = client.post(
        "/orders",
        json={
            "restaurant_id": restaurant["id"],
            "customer_name": "Alice",
            "total": 25.00,
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["customer_name"] == "Alice"
    assert data["status"] == "pending"


def test_create_order_restaurant_not_found(client):
    """POST /orders avec un restaurant inexistant → 404."""
    authenticate_as_client()
    response = client.post(
        "/orders",
        json={"restaurant_id": 999, "customer_name": "Bob", "total": 10.0},
    )
    assert response.status_code == 404


def test_update_order_status(client):
    """PATCH /orders/{id} avec rôle restaurateur → statut mis à jour."""
    restaurant = create_restaurant(client)
    order = create_order(client, restaurant["id"])
    authenticate_as_restaurateur()
    response = client.patch(
        f"/orders/{order['id']}", json={"status": "confirmed"}
    )
    assert response.status_code == 200
    assert response.json()["status"] == "confirmed"


def test_update_order_invalid_status(client):
    """PATCH /orders/{id} avec un statut invalide → 422."""
    restaurant = create_restaurant(client)
    order = create_order(client, restaurant["id"])
    authenticate_as_restaurateur()
    response = client.patch(
        f"/orders/{order['id']}", json={"status": "invalid"}
    )
    assert response.status_code == 422


# ── Tests de sécurité (échecs attendus) ─────────────────────


def test_create_restaurant_without_auth(client):
    """POST /restaurants sans token → 401."""
    remove_auth()
    response = client.post(
        "/restaurants", json={"name": "Test", "address": "123 rue"}
    )
    assert response.status_code == 401


def test_create_order_without_auth(client):
    """POST /orders sans token → 401."""
    remove_auth()
    response = client.post(
        "/orders",
        json={"restaurant_id": 1, "customer_name": "Bob", "total": 10.0},
    )
    assert response.status_code == 401


def test_list_orders_without_auth(client):
    """GET /orders sans token → 401."""
    remove_auth()
    response = client.get("/orders")
    assert response.status_code == 401


def test_create_restaurant_wrong_role(client):
    """POST /restaurants avec rôle client → 403 (pas restaurateur)."""
    authenticate_as_client()
    response = client.post(
        "/restaurants", json={"name": "Test", "address": "123 rue"}
    )
    assert response.status_code == 403


def test_create_order_wrong_role(client):
    """POST /orders avec rôle restaurateur → 403 (pas client)."""
    authenticate_as_restaurateur()
    response = client.post(
        "/orders",
        json={"restaurant_id": 1, "customer_name": "Bob", "total": 10.0},
    )
    assert response.status_code == 403


def test_update_order_wrong_role(client):
    """PATCH /orders/{id} avec rôle client → 403 (pas restaurateur)."""
    restaurant = create_restaurant(client)
    order = create_order(client, restaurant["id"])
    authenticate_as_client()
    response = client.patch(
        f"/orders/{order['id']}", json={"status": "confirmed"}
    )
    assert response.status_code == 403