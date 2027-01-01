# Notes consolidation — Tests et migrations

Tests pytest, fixtures, migrations Alembic.

---

## conftest.py — Fixtures de test (configuration partagée)

### Le rôle

Configure l'environnement de test : base de données dédiée, faux utilisateurs, nettoyage entre chaque test.

### Base de test séparée

```python
TEST_DATABASE_URL = "postgresql+psycopg://resto_app:resto_dev_2026@localhost:5432/resto_db_test"
engine_test = create_engine(TEST_DATABASE_URL)
SessionTest = sessionmaker(bind=engine_test)
```

- Base `resto_db_test` — jamais la base de dev `resto_db`
- Même pattern que database.py : engine + session factory

### Faux utilisateurs (mock JWT)

```python
FAKE_CLIENT = {
    "sub": "test-client-uuid",
    "realm_access": {"roles": ["client"]},
}
FAKE_RESTAURATEUR = {
    "sub": "test-restaurateur-uuid",
    "realm_access": {"roles": ["restaurateur"]},
}
```

- Simulent les payloads JWT sans appeler Keycloak
- `authenticate_as_client()` → remplace `get_current_user` par un lambda qui retourne `FAKE_CLIENT`
- `remove_auth()` → supprime le remplacement → simule un appel sans token

### dependency_overrides — le mécanisme clé

```python
app.dependency_overrides[get_current_user] = lambda: FAKE_CLIENT
app.dependency_overrides[get_db] = _get_test_db
```

- FastAPI permet de remplacer n'importe quel `Depends()` par une autre fonction
- En test, on remplace `get_db` par `_get_test_db` (pointe vers la base de test)
- On remplace `get_current_user` par un faux utilisateur (pas besoin de Keycloak)
- En intégration, c'est comme remplacer un connecteur réel par un bouchon (stub)

### setup_database — nettoyage entre chaque test

```python
@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.create_all(bind=engine_test)   # crée les tables
    redis_client.flushdb()                        # vide le cache
    yield
    Base.metadata.drop_all(bind=engine_test)      # détruit les tables
    redis_client.flushdb()                        # vide le cache
```

- `autouse=True` → s'exécute automatiquement avant/après CHAQUE test
- Chaque test démarre avec une base vide → pas de dépendance entre tests
- `create_all` + `drop_all` = créer/détruire les tables (pas les données, les tables entières)

---

## test_orders.py — Tests CRUD + sécurité

### Helpers (DRY)

```python
def create_restaurant(client):
    authenticate_as_restaurateur()
    return client.post("/restaurants", json={...}).json()
```

- Fonctions utilitaires pour éviter de répéter le setup dans chaque test

### Tests fonctionnels

| Test | Vérifie |
|------|---------|
| test_create_restaurant | POST /restaurants → 201, retourne id + created_at |
| test_list_restaurants | GET /restaurants → 200, public (pas d'auth) |
| test_get_restaurant_not_found | GET /restaurants/999 → 404 |
| test_create_menu_item | POST /menu-items → 201 |
| test_create_menu_item_restaurant_not_found | POST sur restaurant inexistant → 404 |
| test_create_order | POST /orders → 201, status = "pending" |
| test_create_order_restaurant_not_found | POST avec restaurant_id inexistant → 404 |
| test_update_order_status | PATCH /orders/:id → 200, status mis à jour |
| test_update_order_invalid_status | PATCH avec status "invalid" → 422 |

### Tests de sécurité (échecs attendus)

| Test | Vérifie |
|------|---------|
| test_create_restaurant_without_auth | Sans token → 401 |
| test_create_order_without_auth | Sans token → 401 |
| test_list_orders_without_auth | Sans token → 401 |
| test_create_restaurant_wrong_role | Client crée restaurant → 403 |
| test_create_order_wrong_role | Restaurateur crée commande → 403 |
| test_update_order_wrong_role | Client met à jour statut → 403 |

- Les tests de sécurité vérifient que les contrôles **échouent correctement**
- Un contrôle de sécurité ne vaut que s'il a été vu échouer

---

## test_cache.py — Tests du cache Redis

| Test | Vérifie |
|------|---------|
| test_cache_hit | 2e GET identique → servie depuis Redis |
| test_cache_invalidation_on_create | POST restaurant → cache vidé |
| test_cache_menu_invalidation | POST menu-item → cache du menu vidé |
| test_cache_ttl | Clé Redis a un TTL > 0 (pas permanent) |

- Vérifie directement `redis_client.get("restaurants:all")` → prouve que le cache est rempli/vidé
- `redis_client.ttl(...)` → vérifie que la clé expire

---

## test_storage.py — Tests upload/download images

| Test | Vérifie |
|------|---------|
| test_upload_photo | POST photo → 200, retourne image_key |
| test_serve_image | GET /images/:key → 200, retourne les bytes |
| test_serve_image_not_found | Image inexistante → 404 |
| test_upload_requires_restaurateur | Client uploade → 403 |
| test_upload_without_auth | Sans token → 401 |

- `@pytest.mark.skipif(CI)` → les tests d'upload sont skippés en CI (pas de S3Mock)
- `files={"file": ("test.jpg", b"fake image data", "image/jpeg")}` → simule un upload avec de faux bytes

---

## test_messaging.py — Tests publication RabbitMQ

```python
with patch("resto_api.routers.orders.publish_message") as mock_publish:
    client.post("/orders", json={...})
    mock_publish.assert_called_once()
```

- **Mock** : remplace `publish_message` par un faux → pas besoin de RabbitMQ en test
- Vérifie que la fonction est appelée avec les bons arguments (queue, contenu du message)
- En intégration, c'est comme tester un flux avec un connecteur bouchon : on vérifie que le message est bien envoyé, sans le broker réel

---

## test_events.py — Tests publication Kafka

Même pattern que test_messaging.py :
- Mock de `publish_event`
- Vérifie le topic ("order-events"), le type d'événement ("order_created"), et les données (order_id, restaurant_id)

---

## test_search.py — Tests recherche OpenSearch

```python
with patch("resto_api.routers.search.search_restaurants", return_value=mock_results):
    response = client.get("/search?q=pizza")
```

- Mock de la fonction de recherche → pas besoin d'OpenSearch en test
- Vérifie que la route retourne les résultats et que l'auth est requise

---

## test_scheduler.py — Tests purge des commandes

```python
order.created_at = datetime.utcnow() - timedelta(days=31)
with patch("resto_api.scheduler.SessionLocal", SessionTest):
    purge_old_orders()
```

- Simule une commande ancienne (31 jours) et livrée
- Patche `SessionLocal` pour utiliser la base de test
- Vérifie que la purge la supprime, et qu'une commande récente est conservée

---

## Alembic — Migrations de schéma

### env.py — Configuration Alembic

- `config.set_main_option("sqlalchemy.url", os.environ.get("DATABASE_URL", ...))` → URL depuis env var (Docker) ou alembic.ini (local)
- `target_metadata = Base.metadata` → Alembic compare les modèles Python avec la base réelle pour générer les migrations
- `run_migrations_online` → se connecte à la base et applique les migrations
- `run_migrations_offline` → génère le SQL sans se connecter (pour review)

### Migration 1 : ae2e8dcbb980 — Création des 3 tables

```
upgrade:
  CREATE TABLE restaurants  (id, name, address, created_at)
  CREATE TABLE menu_items   (id, restaurant_id FK, name, price, created_at)
  CREATE TABLE orders       (id, restaurant_id FK, customer_name, status ENUM, total, created_at)

downgrade:
  DROP TABLE orders, menu_items, restaurants (dans cet ordre — FK)
```

- `down_revision = None` → première migration, pas de parent
- L'ordre du drop est important : orders/menu_items avant restaurants (FK)

### Migration 2 : 8072ef2f7796 — Ajout image_key

```
upgrade:   ALTER TABLE menu_items ADD COLUMN image_key VARCHAR NULL
downgrade: ALTER TABLE menu_items DROP COLUMN image_key
```

- `down_revision = 'ae2e8dcbb980'` → chaîne de migrations (1 → 2)
- `nullable=True` → un plat peut ne pas avoir de photo
- Migration non destructive : ajouter une colonne nullable ne casse rien

### Analogie intégration

Versionning de contrat d'interface — chaque migration est un changement de version du schéma. On peut avancer (upgrade) ou reculer (downgrade). Comme les versions de format dans un flux d'intégration.