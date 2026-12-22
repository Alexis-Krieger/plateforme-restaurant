"""Routes commandes — création, consultation, changement de statut."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from resto_api.auth import get_current_user, require_role
from resto_api.database import get_db
from resto_api.events import publish_event
from resto_api.messaging import publish_message
from resto_api.models import Order, Restaurant
from resto_api.schemas import OrderCreate, OrderRead, OrderUpdateStatus

router = APIRouter()

logger = logging.getLogger("resto_api")


@router.post("/orders", response_model=OrderRead, status_code=201)
def create_order(data: OrderCreate, db: Session = Depends(get_db), user: dict = Depends(require_role("client"))):
    """Crée une commande. Le statut initial est toujours 'pending'."""
    restaurant = db.get(Restaurant, data.restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant non trouvé")
    order = Order(
        restaurant_id=data.restaurant_id,
        customer_name=data.customer_name,
        total=data.total,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    logger.info(
        "Commande %d créée pour %s (total: %s)", order.id, order.customer_name, order.total
    )
    try:
        publish_message("order_created", {
            "order_id": order.id,
            "restaurant_id": order.restaurant_id,
            "customer_name": order.customer_name,
            "total": float(order.total),
        })
    except Exception:
        logger.warning("RabbitMQ indisponible pour commande %d", order.id)
    try:
        publish_event(
            topic="order-events",
            key=str(order.restaurant_id),
            event={
                "type": "order_created",
                "order_id": order.id,
                "restaurant_id": order.restaurant_id,
                "customer_name": order.customer_name,
                "total": float(order.total),
            },
        )
    except Exception:
        logger.warning("Kafka indisponible pour commande %d", order.id)
    return order


@router.get("/orders", response_model=list[OrderRead])
def list_orders(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    """Liste toutes les commandes."""
    return db.query(Order).all()


@router.get("/orders/{order_id}", response_model=OrderRead)
def get_order(order_id: int, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    """Consulte une commande par son id."""
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    return order


@router.patch("/orders/{order_id}", response_model=OrderRead)
def update_order_status(
    order_id: int, data: OrderUpdateStatus, db: Session = Depends(get_db), user: dict = Depends(require_role("restaurateur"))):
    """Change le statut d'une commande. PATCH = modification partielle."""
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    old_status = order.status
    order.status = data.status
    db.commit()
    db.refresh(order)
    logger.info(
        "Commande %d : %s → %s", order.id, old_status.value, order.status.value
    )
    return order
