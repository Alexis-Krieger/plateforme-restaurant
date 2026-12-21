from datetime import datetime, timedelta
from unittest.mock import patch

from conftest import SessionTest

from resto_api.models import Order
from resto_api.scheduler import purge_old_orders


def test_purge_deletes_old_delivered_orders(client):
    """La purge supprime les commandes delivered de plus de 30 jours."""
    from conftest import authenticate_as_client, authenticate_as_restaurateur

    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto Purge", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat", "price": 10.0})

    authenticate_as_client()
    client.post("/orders", json={
        "restaurant_id": 1,
        "customer_name": "Alice",
        "total": 10.0,
    })

    # Simuler une commande ancienne et livrée
    db = SessionTest()
    order = db.query(Order).first()
    order.status = "delivered"
    order.created_at = datetime.utcnow() - timedelta(days=31)
    db.commit()
    db.close()

    with patch("resto_api.scheduler.SessionLocal", SessionTest):
        purge_old_orders()

    db = SessionTest()
    count = db.query(Order).count()
    db.close()
    assert count == 0


def test_purge_keeps_recent_orders(client):
    """La purge ne supprime pas les commandes récentes."""
    from conftest import authenticate_as_client, authenticate_as_restaurateur

    authenticate_as_restaurateur()
    client.post("/restaurants", json={"name": "Resto Purge", "address": "1 rue Test"})
    client.post("/restaurants/1/menu-items", json={"name": "Plat", "price": 10.0})

    authenticate_as_client()
    client.post("/orders", json={
        "restaurant_id": 1,
        "customer_name": "Bob",
        "total": 15.0,
    })

    with patch("resto_api.scheduler.SessionLocal", SessionTest):
        purge_old_orders()

    db = SessionTest()
    count = db.query(Order).count()
    db.close()
    assert count == 1
