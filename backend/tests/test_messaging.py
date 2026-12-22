from unittest.mock import patch

from conftest import authenticate_as_client, authenticate_as_restaurateur, remove_auth


def test_order_publishes_message(client):
    """La création d'une commande publie un message dans RabbitMQ."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto MQ", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat", "price": 10.0})

    authenticate_as_client()
    with patch("resto_api.routers.orders.publish_message") as mock_publish:
        response = client.post("/orders", json={
            "restaurant_id": 1,
            "customer_name": "Alice",
            "total": 10.0,
        })
        assert response.status_code == 201

        # Vérifier que publish_message a été appelé
        mock_publish.assert_called_once()
        args = mock_publish.call_args
        assert args[0][0] == "order_created"
        assert args[0][1]["customer_name"] == "Alice"
        assert args[0][1]["total"] == 10.0

    remove_auth()


def test_order_message_contains_order_id(client):
    """Le message contient l'id de la commande créée."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto MQ", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat", "price": 10.0})

    authenticate_as_client()
    with patch("resto_api.routers.orders.publish_message") as mock_publish:
        client.post("/orders", json={
            "restaurant_id": 1,
            "customer_name": "Bob",
            "total": 15.0,
        })

        message = mock_publish.call_args[0][1]
        assert "order_id" in message
        assert "restaurant_id" in message
        assert message["restaurant_id"] == 1

    remove_auth()
