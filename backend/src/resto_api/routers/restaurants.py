"""Routes restaurants — CRUD et gestion du menu."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from resto_api.auth import require_role
from resto_api.cache import cache_delete, cache_get, cache_set
from resto_api.database import get_db
from resto_api.models import MenuItem, Restaurant
from resto_api.schemas import (
    MenuItemCreate,
    MenuItemRead,
    RestaurantCreate,
    RestaurantRead,
)
from resto_api.search import index_restaurant

router = APIRouter()

logger = logging.getLogger("resto_api")


@router.post("/restaurants", response_model=RestaurantRead, status_code=201)
def create_restaurant(data: RestaurantCreate, db: Session = Depends(get_db), user: dict = Depends(require_role("restaurateur"))):
    """Crée un restaurant. POST = création d'une nouvelle ressource."""
    restaurant = Restaurant(name=data.name, address=data.address)
    db.add(restaurant)
    db.commit()
    db.refresh(restaurant)
    cache_delete("restaurants:*")
    logger.info("Restaurant %d créé : %s", restaurant.id, restaurant.name)
    try:
        index_restaurant(restaurant.id, restaurant.name, restaurant.address, [])
    except Exception:
        logger.warning("Indexation OpenSearch échouée pour restaurant %d", restaurant.id)
    return restaurant


@router.get("/restaurants", response_model=list[RestaurantRead])
def list_restaurants(db: Session = Depends(get_db)):
    """Liste tous les restaurants. GET sans id = collection entière."""
    cached = cache_get("restaurants:all")
    if cached is not None:
        return cached
    restaurants = db.query(Restaurant).all()
    result = [RestaurantRead.model_validate(r).model_dump() for r in restaurants]
    cache_set("restaurants:all", result)
    return result


@router.get("/restaurants/{restaurant_id}", response_model=RestaurantRead)
def get_restaurant(restaurant_id: int, db: Session = Depends(get_db)):
    """Consulte un restaurant par son id. GET avec id = ressource unique."""
    cached = cache_get(f"restaurants:{restaurant_id}")
    if cached is not None:
        return cached
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant non trouvé")
    result = RestaurantRead.model_validate(restaurant).model_dump()
    cache_set(f"restaurants:{restaurant_id}", result)
    return result


@router.post(
    "/restaurants/{restaurant_id}/menu-items",
    response_model=MenuItemRead,
    status_code=201,
)
def create_menu_item(
    restaurant_id: int, data: MenuItemCreate, db: Session = Depends(get_db), user: dict = Depends(require_role("restaurateur"))):
    """Ajoute un article au menu d'un restaurant."""
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise HTTPException(status_code=404, detail="Restaurant non trouvé")
    item = MenuItem(restaurant_id=restaurant_id, name=data.name, price=data.price)
    db.add(item)
    db.commit()
    db.refresh(item)
    cache_delete(f"menu:{restaurant_id}")
    logger.info("Article '%s' ajouté au restaurant %d", item.name, restaurant_id)
    items = db.query(MenuItem).filter(MenuItem.restaurant_id == item.restaurant_id).all()
    try:
        index_restaurant(item.restaurant_id, restaurant.name, restaurant.address, [i.name for i in items])
    except Exception:
        logger.warning("Indexation OpenSearch échouée pour restaurant %d", item.restaurant_id)
    return item


@router.get(
    "/restaurants/{restaurant_id}/menu-items", response_model=list[MenuItemRead]
)
def list_menu_items(restaurant_id: int, db: Session = Depends(get_db)):
    """Liste les articles du menu d'un restaurant."""
    cached = cache_get(f"menu:{restaurant_id}")
    if cached is not None:
        return cached
    items = db.query(MenuItem).filter(MenuItem.restaurant_id == restaurant_id).all()
    result = [MenuItemRead.model_validate(i).model_dump() for i in items]
    cache_set(f"menu:{restaurant_id}", result)
    return result
