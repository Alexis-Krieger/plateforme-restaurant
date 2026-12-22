"""Schémas Pydantic — contrats d'échange de l'API (entrée / sortie).

Create = ce que le client envoie (peu de champs, validés automatiquement).
Read   = ce que l'API renvoie (tous les champs, y compris ceux générés par la base).
Pydantic rejette les données invalides avec une erreur 422 — pas de validation manuelle.
"""

from datetime import datetime

from pydantic import BaseModel

from resto_api.models import OrderStatus

# ── Restaurants ──────────────────────────────────────────────

class RestaurantCreate(BaseModel):
    """Ce que le client envoie pour créer un restaurant."""
    name: str
    address: str


class RestaurantRead(BaseModel):
    """Ce que l'API renvoie quand on consulte un restaurant."""
    id: int
    name: str
    address: str
    created_at: datetime

    # Permet à Pydantic de lire les attributs d'un objet SQLAlchemy
    # Sans ça, Pydantic attend un dictionnaire et refuse un objet ORM
    model_config = {"from_attributes": True}


# ── Articles du menu ─────────────────────────────────────────

class MenuItemCreate(BaseModel):
    """Ce que le client envoie pour ajouter un article au menu."""
    name: str
    price: float


class MenuItemRead(BaseModel):
    """Ce que l'API renvoie pour un article du menu."""
    id: int
    restaurant_id: int
    name: str
    price: float
    image_key: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Commandes ────────────────────────────────────────────────

class OrderCreate(BaseModel):
    """Ce que le client envoie pour passer une commande."""
    restaurant_id: int
    customer_name: str
    total: float


class OrderRead(BaseModel):
    """Ce que l'API renvoie pour une commande."""
    id: int
    restaurant_id: int
    customer_name: str
    status: OrderStatus
    total: float
    created_at: datetime

    model_config = {"from_attributes": True}


class OrderUpdateStatus(BaseModel):
    """Ce que le client envoie pour changer le statut d'une commande."""
    status: OrderStatus

