# Notes consolidation — Backend API

Fichiers de la couche API : connexion DB, configuration, schémas, orchestrateur, routes.

---

## database.py — Connexion PostgreSQL

```python
engine = create_engine(settings.database_url, echo=False)
```

- `engine` = **pool de connexions** vers PostgreSQL. Créé une seule fois, partagé par toute l'app
- Comme un standard téléphonique : au lieu de rappeler à chaque requête, on garde des lignes ouvertes
- `echo=False` = pas de log SQL (mettre `True` pour débugger)

```python
SessionLocal = sessionmaker(bind=engine)
```

- `SessionLocal` = **fabrique** de sessions, pas une session elle-même
- Comme une photocopieuse : `SessionLocal` est la machine, `SessionLocal()` produit une copie
- Chaque requête API aura sa propre session

```python
class Base(DeclarativeBase):
    pass
```

- Classe mère vide dont tous les modèles héritent (Restaurant, MenuItem, Order)
- SQLAlchemy et Alembic l'utilisent pour savoir quelles tables existent

```python
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
```

- Utilisé avec `Depends(get_db)` dans toutes les routes
- `yield` = **prêt** de la session à la route
  1. Crée la session
  2. `yield` la donne à la route
  3. La route fait ses requêtes
  4. `finally` ferme la session (même si la route plante)
- Garantit qu'on ne laisse jamais une connexion ouverte qui traîne
- Analogie intégration : ouvrir connexion → traiter → fermer, le `try/finally` est le filet de sécurité

### Pool de connexions vs Session — quelle différence ?

```
Pool (engine) -- couche reseau, les tuyaux TCP
+-----------------------------------------------------+
|  App Python                          PostgreSQL      |
|      |                                   |           |
|      +-- connexion TCP 1 -------------->|           |
|      +-- connexion TCP 2 -------------->|           |
|      +-- connexion TCP 3 -------------->|           |
|      +-- connexion TCP 4 -------------->|           |
|      +-- connexion TCP 5 -------------->|           |
+-----------------------------------------------------+
  -> Cree une seule fois, partage par toute l'app
  -> Ouvrir un TCP c'est lent (~50ms), le pool les garde ouvertes

Session -- couche logique, une conversation sur un tuyau
+-----------------------------------------------------+
|  Route 1 -> Session A -> emprunte conn 3             |
|              -> SELECT * FROM restaurants             |
|              -> commit                                |
|              -> rend conn 3 au pool                   |
|                                                       |
|  Route 2 -> Session B -> emprunte conn 1             |
|              -> INSERT INTO orders                    |
|              -> commit                                |
|              -> rend conn 1 au pool                   |
|                                                       |
|  Route 3 -> Session C -> emprunte conn 3 (reutilisee)|
|              -> SELECT * FROM orders                  |
|              -> commit                                |
|              -> rend conn 3 au pool                   |
+-----------------------------------------------------+
  -> Creee a chaque requete API (une session par route)
  -> Emprunte une connexion du pool, la rend apres
```

- **Pool (engine)** = le câble réseau — investissement fixe, partagé
- **Session** = un message sur le câble — envoyé, réponse reçue, terminé
- On ne crée pas un nouveau câble pour chaque message : on garde le câble (pool) et on envoie des messages dessus (sessions)

---

## config.py — Configuration centralisée

### Chaîne de priorité

```
OpenBao (secrets) > Variable d'environnement (Docker) > Valeur par défaut (dev local)
```

### Les 3 blocs

**1. `_read_vault_secret()`** — lit un secret dans OpenBao
- Si `BAO_ADDR` ou `BAO_TOKEN` pas définis → retourne `None` immédiatement
- Si OpenBao plante → retourne `None` (dégradation gracieuse)
- Utilisé seulement quand OpenBao est déployé (Docker Compose avec openbao)

**2. `Settings(BaseSettings)`** — le registre de paramètres
- Chaque attribut = un paramètre avec sa valeur par défaut (dev local)
- `BaseSettings` lit **automatiquement** les variables d'environnement du même nom
  - Ex : si `DATABASE_URL` existe dans l'env → remplace la valeur par défaut
  - En Docker Compose : `DATABASE_URL=...@postgres:5432/...` (conteneur, pas localhost)
  - En AWS ECS : `DATABASE_URL=...@endpoint-rds:5432/...` (RDS managé)

**3. `_build_settings()` → `settings`** — singleton
- Construit les Settings (env vars)
- Surcharge le mot de passe DB avec OpenBao si disponible
- `split('@')[1]` garde host:port/db, remplace juste user:password
- Créé **une seule fois** à l'import, partagé par tous les modules

### Comment la même config marche partout

```
Dev local   → valeurs par défaut        → localhost:5432
Docker      → env vars dans compose.yaml → postgres:5432
CI (GitHub) → env vars dans ci.yml       → localhost:5432 (service PostgreSQL)
AWS ECS     → env vars dans ecs.tf       → endpoint-rds:5432
```

### Comment OpenBao est peuplé ?

```
docker compose up
  |
  +-- openbao demarre (coffre-fort vide)
  |
  +-- openbao-init execute init-secrets.sh
  |     +-- vault kv put secret/resto/database username=resto_app password=...
  |     +-- vault kv put secret/resto/keycloak ...
  |     +-- vault kv put secret/resto/rabbitmq ...
  |
  +-- api demarre
        +-- config.py :: _read_vault_secret("resto/database", "password")
              +-- lit le mot de passe depuis OpenBao [OK]
```

- Sans le script d'init, OpenBao est vide → `_read_vault_secret` retourne `None` → valeur par défaut
- En AWS : c'est Terraform (`secrets.tf`) qui crée le secret, et `ecs.tf` le passe via env var `DATABASE_URL`
- Même principe qu'en intégration : un référentiel de secrets doit être peuplé avant que les flux le consultent

### Analogie intégration

Registre de paramétrage central — comme dans un ESB, un fichier de config qui dit "la base est là, le broker est là". Sauf qu'ici c'est dynamique : même classe, même code, seules les variables d'environnement changent entre les environnements.

---

## schemas.py — Contrats d'échange (Pydantic)

### Le pattern Create / Read

```
Client                         API                          PostgreSQL
  |                             |                              |
  |  POST /restaurants          |                              |
  |  { name, address }          |                              |
  |  ---- RestaurantCreate ---> |                              |
  |                             |  INSERT -> id, created_at    |
  |                             |  <-------------------------  |
  |  { id, name, address,       |                              |
  |    created_at }             |                              |
  |  <-- RestaurantRead ------  |                              |
```

- **Create** = le strict minimum pour créer (ex: 2 champs — name, address)
- **Read** = tout ce qu'on retourne (ex: 4 champs — + id, created_at générés par la DB)
- **UpdateStatus** = contrat de modification partielle (PATCH — juste le status)

### Validation automatique

- Pydantic valide les types automatiquement : si `name` manque ou `address` est un nombre → erreur **422**
- Zéro ligne de validation écrite manuellement

### `model_config = {"from_attributes": True}`

- Permet à Pydantic de lire un objet SQLAlchemy (attributs `.id`, `.name`)
- Sans ça, Pydantic attend un dictionnaire `{"id": 1, "name": "..."}` et refuse l'objet ORM

### Pourquoi pas un seul schéma ?

- En création, le client devrait envoyer `id` et `created_at` → absurde (c'est la DB qui les génère)
- Ou tout en optionnel → on perd la validation (le client pourrait oublier `name`)
- Deux schémas = chaque direction a son propre contrat, strict et clair

### Analogie intégration

Contrat d'interface — le message entrant n'a pas la même structure que le sortant. L'API enrichit les données (id, timestamp) entre les deux. Même principe qu'un mapping de flux : entrée ≠ sortie.

---

## main.py — Orchestrateur de l'API

### Setup

- `FastAPI(root_path=...)` → préfixe d'URL derrière un reverse proxy (Nginx: `/api/restaurants` → API voit `/restaurants`)
- `Instrumentator()` → Prometheus collecte automatiquement latence, nb requêtes, codes HTTP → expose sur `/metrics`
- `ensure_index()` → essaie de créer l'index OpenSearch au démarrage, warning si indisponible (dégradation gracieuse)

### Middleware log_requests

```
Requête arrive → start chrono → route → stop chrono → log JSON → réponse part
```

- S'exécute **autour** de chaque requête (avant + après), comme un intercepteur dans un ESB
- Produit un log JSON structuré : method, path, status, duration_ms, client_ip
- C'est ce qu'on voit dans CloudWatch

### CORS

- Le navigateur bloque les requêtes vers un domaine différent de la page
- Frontend `localhost:5173` → API `localhost:8000` = domaines différents → bloqué
- `CORSMiddleware` dit au navigateur "ces origines ont le droit d'appeler mon API"

### Exception handler global

- Filet de sécurité : si une route plante avec une exception non attrapée
- Renvoie un JSON propre `{"detail": "Erreur interne du serveur"}` (pas de stacktrace = pas de fuite d'info)
- Log l'erreur complète côté serveur

### include_router — branchement des domaines

- `main.py` ne contient **aucune logique métier**
- Il orchestre : branche les 5 routers (health, search, restaurants, orders, images)
- Comme un ESB qui connecte les sous-flux sans contenir de logique

### Flux complet d'une requête

```
Requete HTTP arrive
  |
  v
Middleware log_requests (start chrono)
  |
  v
Middleware CORS (verifie l'origine)
  |
  v
Router correspondant (restaurants, orders...)
  |
  +-- OK -> reponse JSON
  +-- Exception -> exception_handler -> 500 JSON + log erreur
  |
  v
Middleware log_requests (stop chrono, log JSON)
  |
  v
Reponse HTTP part
```

---

## routers/restaurants.py — Routes CRUD restaurants

### La signature des routes — 3 injections

```python
def create_restaurant(data: RestaurantCreate, db: Session = Depends(get_db), 
                      user: dict = Depends(require_role("restaurateur"))):
```

- `data: RestaurantCreate` → Pydantic valide le body JSON (422 si invalide)
- `Depends(get_db)` → injecte une session DB (le yield de database.py)
- `Depends(require_role("restaurateur"))` → vérifie JWT + rôle (401 sans token, 403 sans le bon rôle)
- Les 3 Depends s'exécutent **avant** le code — si un seul échoue, la route ne s'exécute pas

### CRUD PostgreSQL — le cycle d'écriture

```python
restaurant = Restaurant(name=data.name, address=data.address)  # 1. objet Python (pas en base)
db.add(restaurant)                                              # 2. marqué pour insertion
db.commit()                                                     # 3. INSERT envoyé à PostgreSQL
db.refresh(restaurant)                                          # 4. relit la base → récupère id + created_at
```

### Invalidation du cache

- `cache_delete("restaurants:*")` après un POST → la liste en cache est périmée
- Au prochain GET, cache vide → requête DB → cache rempli à nouveau

### Indexation OpenSearch (dégradation gracieuse)

- `index_restaurant(...)` ajoute dans l'index de recherche
- Si OpenSearch down → warning, le restaurant est quand même créé en base
- Source de vérité = PostgreSQL, pas OpenSearch

### Pattern cache-aside (GET /restaurants)

```
1ère requête : Redis MISS → PostgreSQL SELECT → Redis SET → réponse (~50ms)
2ème requête : Redis HIT → réponse directe (~2ms)
```

1. `cache_get("restaurants:all")` → chercher dans Redis
2. Si hit → retourner directement (pas de requête SQL)
3. Si miss → `db.query(Restaurant).all()` → PostgreSQL
4. `cache_set(...)` → stocker dans Redis (TTL 300s)
5. Retourner

- `model_validate(r).model_dump()` → convertit objet SQLAlchemy en dict JSON pour Redis

### create_menu_item — même logique + réindexation

- Vérifie que le restaurant existe (404 sinon)
- Invalide le cache du menu (`menu:{restaurant_id}`)
- Réindexe le restaurant dans OpenSearch **avec** les noms des plats (chercher "pizza" → trouve le restaurant)

### Les clés Redis — convention de nommage

```
Redis (cle -> valeur)
---------------------------------------------
"restaurants:all"    -> [{"id":1, "name":"Pizza Roma", ...}, {"id":2, ...}]
"restaurants:1"      -> {"id":1, "name":"Pizza Roma", "address":"..."}
"restaurants:42"     -> {"id":42, "name":"Sushi Tokyo", "address":"..."}
"menu:1"             -> [{"id":1, "name":"Margherita", "price":12}, ...]
"menu:42"            -> [{"id":5, "name":"Sashimi", "price":18}, ...]
```

- Convention choisie : `domaine:identifiant` (restaurants:all, restaurants:42, menu:1)
- `cache_delete("restaurants:*")` → le `*` est un pattern Redis, supprime toutes les clés `restaurants:*`

### Cycle de vie d'une clé Redis

```
1. GET /restaurants (1ère fois)
   cache_get("restaurants:all") → MISS (clé n'existe pas)
   → PostgreSQL SELECT
   → cache_set("restaurants:all", result) → CRÉE la clé, TTL 300s

2. GET /restaurants (dans les 5 min)
   cache_get("restaurants:all") → HIT (clé existe)
   → retourne directement, pas de requête SQL

3. Après 300 secondes
   → Redis supprime automatiquement la clé (TTL expiré) → retour au cas 1

4. POST /restaurants
   → INSERT PostgreSQL
   → cache_delete("restaurants:*") → SUPPRIME la clé → retour au cas 1
```

- Pas de "création initiale" — la clé apparaît au premier GET, disparaît au TTL ou à l'invalidation
- Si Redis redémarre, toutes les clés disparaissent → repart de zéro (données toujours dans PostgreSQL)
- PostgreSQL = source de vérité, Redis = accélérateur. Si Redis disparaît, on perd la vitesse, pas les données

---

## routers/orders.py — Routes commandes

### create_order — POST /orders

- `require_role("client")` → seul un client peut commander (RBAC)
- Vérifie que le restaurant existe (404 sinon) — contrôle de référentiel avant insertion
- `status` pas dans le body → automatiquement `pending` (valeur par défaut du modèle)

### Double publication après la création

```
POST /orders
  |
  +-- PostgreSQL (INSERT)     <- source de verite
  |
  +-- RabbitMQ (message)      <- tache unique : UN worker envoie UN email
  |     +-- worker.py
  |
  +-- Kafka (evenement)       <- diffusion : N consumers lisent le meme evenement
        +-- notification_worker.py
        +-- analytics_worker.py
```

- **RabbitMQ** = "fais cette tâche" (point-à-point, message disparaît après consommation)
- **Kafka** = "cet événement s'est produit" (pub/sub, événement reste, N consumers le lisent)
- Les deux en `try/except` → si down, warning mais la commande est créée quand même
- En vrai projet on choisirait l'un ou l'autre — ici c'est pédagogique

### Kafka key = restaurant_id

- `key=str(order.restaurant_id)` → tous les événements d'un même restaurant dans la même partition
- Garantit l'ordre des événements par restaurant

### update_order_status — PATCH /orders/:id

- `require_role("restaurateur")` → seul le restaurateur change le statut
- Machine à états : pending → confirmed → preparing → ready → delivered (ou cancelled)
- PATCH = modification partielle (juste le status, pas tout l'objet)

### Pas de cache sur les commandes

- Les commandes changent souvent de statut → cache invalidé en permanence → inutile
- Contrairement aux restaurants qui changent rarement

---

## routers/images.py — Upload de photos et proxy S3

### Deux routes, deux rôles

- **POST /menu-items/:item_id/photo** → le restaurateur uploade une photo
- **GET /images/:path** → le navigateur affiche une image (proxy vers S3)

### Upload — flux complet

```
Restaurateur uploade une photo
  |
  v
1. Depends : verifie token + role restaurateur
2. Cherche le plat en base (404 si n'existe pas)
3. Construit la cle S3 : "menu/{restaurant_id}/{item_id}/{filename}"
4. file.file.read() -> lit les bytes du fichier
5. upload_file(key, data, content_type) -> envoie dans S3
6. item.image_key = key -> stocke la CLE en base (pas le fichier !)
7. cache_delete("menu:{restaurant_id}") -> invalide le cache
8. Retourne {"image_key": "menu/1/2/pizza.jpg"}
```

- La base stocke la **clé** (référence), S3 stocke le **fichier** (bytes)
- Comme dans un SI : la base métier stocke la référence GED, pas le document

### Proxy — GET /images/:path

```python
@router.get("/images/{path:path}")   # {path:path} capture tout, y compris les /
def serve_image(path: str):
    data, content_type = get_file(path)   # va chercher dans S3
    return Response(content=data, media_type=content_type)
```

- Le frontend ne parle jamais directement à S3
- En prod avec beaucoup de trafic → CDN (CloudFront) ou presigned URLs

### Le cheminement complet des URLs (avec Nginx)

```
1. Navigateur demande la page
   https://resto.local/restaurants/1
   -> Nginx : location / -> http://frontend:80/restaurants/1
   -> React retourne index.html (SPA)
   -> React Router affiche RestaurantDetail

2. React demande les plats
   https://resto.local/api/restaurants/1/menu-items
   -> Nginx : location /api/ retire /api/ -> http://api:8000/restaurants/1/menu-items
   -> restaurants.py :: list_menu_items(1)
   -> retourne JSON avec image_key pour chaque plat

3. React affiche l'image
   https://resto.local/api/images/menu/1/2/pizza.jpg
   -> Nginx retire /api/ -> http://api:8000/images/menu/1/2/pizza.jpg
   -> images.py :: serve_image("menu/1/2/pizza.jpg")
   -> storage.py -> http://minio:9000/resto-images/menu/1/2/pizza.jpg
   -> retourne les bytes JPEG au navigateur
```

### Nginx — le reverse proxy (point d'entrée unique)

```
Nginx evalue les location par specificite :
  /api/*   -> http://api:8000/       (FastAPI)
  /auth/*  -> http://keycloak:8080   (Keycloak)
  /*       -> http://frontend:80     (React) -- catch-all
```

- HTTPS (chiffré) entre navigateur et Nginx
- HTTP (pas chiffré) entre Nginx et les services internes (réseau Docker privé)
- C'est le pattern **TLS termination** : un seul certificat à gérer
- En AWS : l'ALB fait le même rôle que Nginx

---

## routers/search.py — Route de recherche

Une seule route : `GET /search?q=pizza`

- `Depends(get_current_user)` — authentifié (JWT vérifié)
- Appelle `search_restaurants(q)` de search.py (OpenSearch multi_match + fuzziness)
- Si OpenSearch est down --> 503 "Recherche indisponible" (dégradation gracieuse)
