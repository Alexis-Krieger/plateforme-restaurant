"""Point central de l'API — définit toutes les routes (endpoints).

Chaque route orchestre : authentification → validation → persistance → cache → indexation → réponse.
C'est un contrôleur (au sens MVC) ou un middleware d'intégration : il relie les modules sans
contenir de logique métier complexe. Les dépendances optionnelles (OpenSearch, RabbitMQ, Kafka)
sont appelées en try/except pour que l'API reste fonctionnelle même si un service annexe est down.
"""

import logging
import os
import time

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import Gauge
from prometheus_fastapi_instrumentator import Instrumentator
from sqlalchemy import text
from sqlalchemy.orm import Session

from resto_api.auth import get_current_user, require_role
from resto_api.cache import cache_delete, cache_get, cache_set
from resto_api.database import get_db
from resto_api.events import publish_event
from resto_api.logging_config import setup_logging
from resto_api.messaging import publish_message
from resto_api.models import MenuItem, Order, Restaurant
from resto_api.schemas import (
    MenuItemCreate,
    MenuItemRead,
    OrderCreate,
    OrderRead,
    OrderUpdateStatus,
    RestaurantCreate,
    RestaurantRead,
)
from resto_api.search import ensure_index, index_restaurant, search_restaurants
from resto_api.storage import get_file, upload_file

setup_logging()

# Point d'entrée ASGI — Uvicorn charge cet objet via "resto_api.main:app"

app = FastAPI(
    title="Resto API",
    version="0.1.0",
    root_path=os.getenv("ROOT_PATH", ""),
)
Instrumentator().instrument(app).expose(app)

try:
    ensure_index()
except Exception:
    logger = logging.getLogger("resto_api")
    logger.warning("OpenSearch indisponible au démarrage — l'index sera créé au premier appel")

@app.middleware("http")
async def log_requests(request, call_next):
    start = time.time()
    response = await call_next(request)
    duration_ms = round((time.time() - start) * 1000)
    logger.info(
        "request",
        extra={
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
            "client_ip": request.client.host,
        },
    )
    return response

# CORS — autorise le frontend à appeler l'API depuis un autre port
# Sans ça, le navigateur bloque les requêtes (sécurité same-origin)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost", "http://resto.local", "https://resto.local"],
    allow_methods=["*"],
    allow_headers=["*"],
)

logger = logging.getLogger("resto_api")


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Attrape toute exception non gérée → log + réponse JSON propre.

    Sans ça, une erreur inattendue renvoie du HTML brut au client.
    En intégration, c'est l'équivalent d'un dead letter : on capture, on trace, on répond.
    """
    logger.error("Erreur non gérée sur %s %s : %s", request.method, request.url, exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erreur interne du serveur"},
    )


try:
    health_gauge = Gauge(
        "app_dependency_up",
        "État des dépendances (1=ok, 0=ko)",
        ["dependency"],
    )
except ValueError:
    from prometheus_client import REGISTRY
    health_gauge = REGISTRY._names_to_collectors["app_dependency_up"]

@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    checks = {}

    # PostgreSQL
    try:
        db.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
        health_gauge.labels(dependency="postgres").set(1)
    except Exception:
        checks["postgres"] = "ko"
        health_gauge.labels(dependency="postgres").set(0)

    # Redis
    try:
        from resto_api.cache import redis_client
        redis_client.ping()
        checks["redis"] = "ok"
        health_gauge.labels(dependency="redis").set(1)
    except Exception:
        checks["redis"] = "ko"
        health_gauge.labels(dependency="redis").set(0)

    status = "ok" if all(v == "ok" for v in checks.values()) else "degraded"
    code = 200 if status == "ok" else 503

    return JSONResponse(
        status_code=code,
        content={"status": status, "checks": checks},
    )

@app.get("/search")
def search(q: str, user: dict = Depends(get_current_user)):
    """Recherche des restaurants par texte (nom, adresse, plats)."""
    try:
        return search_restaurants(q)
    except Exception:
        raise HTTPException(status_code=503, detail="Recherche indisponible")
# ── Restaurants ──────────────────────────────────────────────

@app.post("/restaurants", response_model=RestaurantRead, status_code=201)
def create_restaurant(data: RestaurantCreate, db: Session = Depends(get_db), user: dict = Depends(require_role("restaurateur"))):
    """Crée un restaurant. POST = création d'une nouvelle ressource."""
    restaurant = Restaurant(name=data.name, address=data.address)
    db.add(restaurant)
    db.commit()
    # refresh recharge l'objet depuis la base (récupère id et created_at générés par PostgreSQL)
    db.refresh(restaurant)
    cache_delete("restaurants:*")
    logger.info("Restaurant %d créé : %s", restaurant.id, restaurant.name)
    try:
        index_restaurant(restaurant.id, restaurant.name, restaurant.address, [])
    except Exception:
        logger.warning("Indexation OpenSearch échouée pour restaurant %d", restaurant.id)
    return restaurant


@app.get("/restaurants", response_model=list[RestaurantRead])
def list_restaurants(db: Session = Depends(get_db)):
    """Liste tous les restaurants. GET sans id = collection entière."""
    cached = cache_get("restaurants:all")
    if cached is not None:
        return cached
    restaurants = db.query(Restaurant).all()
    result = [RestaurantRead.model_validate(r).model_dump() for r in restaurants]
    cache_set("restaurants:all", result)
    return result


@app.get("/restaurants/{restaurant_id}", response_model=RestaurantRead)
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


# ── Articles du menu ─────────────────────────────────────────

@app.post(
    "/restaurants/{restaurant_id}/menu-items",
    response_model=MenuItemRead,
    status_code=201,
)
def create_menu_item(
    restaurant_id: int, data: MenuItemCreate, db: Session = Depends(get_db), user: dict = Depends(require_role("restaurateur"))):
    """Ajoute un article au menu d'un restaurant.

    L'URL imbriquée /restaurants/{id}/menu-items exprime la relation parent-enfant.
    """
    # Vérifier que le restaurant existe avant de créer l'article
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


@app.get(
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


@app.post("/menu-items/{item_id}/photo")
def upload_menu_item_photo(
    item_id: int,
    file: UploadFile,
    db: Session = Depends(get_db),
    user: dict = Depends(require_role("restaurateur")),
):
    """Upload une photo pour un article du menu."""
    # Vérifier que l'article existe
    item = db.query(MenuItem).filter(MenuItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Article non trouvé")

    # Construire la clé S3 : menu/{restaurant_id}/{item_id}/{nom_fichier}
    key = f"menu/{item.restaurant_id}/{item_id}/{file.filename}"

    # Lire le contenu et uploader dans S3
    data = file.file.read()
    upload_file(key, data, file.content_type)

    # Sauvegarder la clé dans la base (métadonnée)
    item.image_key = key
    db.commit()
    cache_delete(f"menu:{item.restaurant_id}")
    return {"image_key": key}


@app.get("/images/{path:path}")
def serve_image(path: str):
    """Sert une image depuis S3 — proxy transparent."""
    try:
        data, content_type = get_file(path)
    except Exception:
        raise HTTPException(status_code=404, detail="Image non trouvée")
    return Response(content=data, media_type=content_type)

# ── Commandes ────────────────────────────────────────────────

@app.post("/orders", response_model=OrderRead, status_code=201)
def create_order(data: OrderCreate, db: Session = Depends(get_db), user: dict = Depends(require_role("client"))):
    """Crée une commande. Le statut initial est toujours 'pending'."""
    # Vérifier que le restaurant existe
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
    # Publier un événement dans RabbitMQ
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


@app.get("/orders", response_model=list[OrderRead])
def list_orders(db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    """Liste toutes les commandes."""
    return db.query(Order).all()


@app.get("/orders/{order_id}", response_model=OrderRead)
def get_order(order_id: int, db: Session = Depends(get_db), user: dict = Depends(get_current_user)):
    """Consulte une commande par son id."""
    order = db.get(Order, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Commande non trouvée")
    return order


@app.patch("/orders/{order_id}", response_model=OrderRead)
def update_order_status(
    order_id: int, data: OrderUpdateStatus, db: Session = Depends(get_db), user: dict = Depends(require_role("restaurateur"))):
    """Change le statut d'une commande.

    PATCH = modification partielle (on ne touche qu'un champ, pas toute la ressource).
    """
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
