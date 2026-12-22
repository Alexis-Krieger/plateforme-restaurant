"""Modèles SQLAlchemy — définition des tables PostgreSQL.

Chaque classe = une table. Les types Python (Mapped[int], Mapped[str]) guident les types SQL.
ForeignKey = contrainte d'intégrité (contrôle de référentiel).
relationship = raccourci Python pour naviguer entre objets liés (pas une colonne en base).
"""

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from resto_api.database import Base


class OrderStatus(enum.Enum):
    """États possibles d'une commande — machine à états simple.

    Le cycle normal : pending → confirmed → preparing → ready → delivered
    À tout moment avant "preparing", on peut annuler → cancelled
    """
    pending = "pending"
    confirmed = "confirmed"
    preparing = "preparing"
    ready = "ready"
    delivered = "delivered"
    cancelled = "cancelled"


class Restaurant(Base):
    """Table 'restaurants' — un établissement inscrit sur la plateforme."""
    __tablename__ = "restaurants"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str] = mapped_column(String(255))
    # server_default = c'est PostgreSQL qui génère la date, pas Python
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relations — permettent de naviguer en Python : restaurant.menu_items, restaurant.orders
    # back_populates = lien bidirectionnel (chaque côté connaît l'autre)
    menu_items: Mapped[list["MenuItem"]] = relationship(back_populates="restaurant")
    orders: Mapped[list["Order"]] = relationship(back_populates="restaurant")


class MenuItem(Base):
    """Table 'menu_items' — un article dans le menu d'un restaurant."""
    __tablename__ = "menu_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Clé étrangère → contrat entre tables : cet article appartient à un restaurant
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    name: Mapped[str] = mapped_column(String(100))
    # Numeric(10, 2) = 10 chiffres max, 2 décimales — adapté pour des prix
    price: Mapped[float] = mapped_column(Numeric(10, 2))
    image_key: Mapped[str | None] = mapped_column(default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Côté inverse de la relation : menu_item.restaurant → l'objet Restaurant parent
    restaurant: Mapped["Restaurant"] = relationship(back_populates="menu_items")


class Order(Base):
    """Table 'orders' — une commande passée par un client."""
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    restaurant_id: Mapped[int] = mapped_column(ForeignKey("restaurants.id"))
    customer_name: Mapped[str] = mapped_column(String(100))
    # Enum stocké en base — PostgreSQL crée un type SQL dédié
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus), default=OrderStatus.pending
    )
    total: Mapped[float] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    restaurant: Mapped["Restaurant"] = relationship(back_populates="orders")

