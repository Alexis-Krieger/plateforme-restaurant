from unittest.mock import patch

from conftest import authenticate_as_client, authenticate_as_restaurateur, remove_auth


def test_order_publishes_kafka_event(client):
    """La création d'une commande publie un événement Kafka."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto Kafka", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat", "price": 10.0})

    authenticate_as_client()
    with patch("resto_api.routers.orders.publish_event") as mock_event:
        response = client.post("/orders", json={
            "restaurant_id": 1,
            "customer_name": "Alice",
            "total": 10.0,
        })
        assert response.status_code == 201
        mock_event.assert_called_once()

    remove_auth()


def test_kafka_event_contains_order_data(client):
    """L'événement Kafka contient les données de la commande."""
    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto Kafka", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat", "price": 10.0})

    authenticate_as_client()
    with patch("resto_api.routers.orders.publish_event") as mock_event:
        client.post("/orders", json={
            "restaurant_id": 1,
            "customer_name": "Bob",
            "total": 15.0,
        })

        args = mock_event.call_args
        topic = args[1].get("topic") or args[0][0]
        event = args[1].get("event") or args[0][2]

        assert topic == "order-events"
        assert event["type"] == "order_created"
        assert "order_id" in event
        assert event["restaurant_id"] == 1

    remove_auth()