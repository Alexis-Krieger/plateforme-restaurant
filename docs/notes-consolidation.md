# Notes de consolidation

Notes prises pendant la relecture du code, fichier par fichier. Le but : comprendre chaque ligne, pas juste "ce que ça fait globalement".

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

## cache.py — Résilience Redis (3 couches de protection)

### Architecture : pourquoi 3 couches ?

Le cache Redis est un **accélérateur**, pas un composant critique. S'il tombe, l'API doit continuer à fonctionner (juste plus lentement, via PostgreSQL). D'où 3 couches défensives empilées :

```
Requete cache
  |
  v
+---------------------------------------------------+
|  Couche 3 -- Degradation gracieuse (try/except)    |
|  cache_get() / cache_set() / cache_delete()        |
|  -> Si tout echoue -> return None + warning        |
|                                                     |
|  +-------------------------------------------------+
|  |  Couche 2 -- Circuit Breaker (@redis_breaker)   |
|  |  -> Si Redis a plante 2 fois -> STOP pendant    |
|  |    30s, on n'essaie meme plus                    |
|  |                                                  |
|  |  +----------------------------------------------+
|  |  |  Couche 1 -- Retry (@retry)                  |
|  |  |  -> 2 tentatives, delai exponentiel          |
|  |  |  -> Gere les micro-coupures reseau           |
|  |  +----------------------------------------------+
|  +-------------------------------------------------+
+---------------------------------------------------+
```

### Couche 1 — Retry (tenacity)

```python
@retry(
    retry=retry_if_exception_type((redis.ConnectionError, redis.TimeoutError)),
    stop=stop_after_attempt(2),
    wait=wait_exponential(multiplier=0.5, max=4),
    reraise=True,
)
def _cache_get(key):
```

- Réessaie **seulement** sur `ConnectionError` ou `TimeoutError` (pas sur les erreurs de données)
- 2 tentatives max (pas de boucle infinie)
- Délai exponentiel : 0.5s, puis 1s (pas de bombardement)
- `reraise=True` → si les 2 essais échouent, relance l'exception (pour que le circuit breaker la compte)

### Couche 2 — Circuit Breaker (pybreaker)

```python
redis_breaker = pybreaker.CircuitBreaker(
    fail_max=2,        # 2 échecs → circuit ouvert
    reset_timeout=30,  # 30 secondes avant de réessayer
)
```

Les 3 états du circuit breaker :

```
  +---------+        2 echecs          +---------+
  |  CLOSED  | ----------------------> |  OPEN   |
  | (normal) |                         | (stop)  |
  +---------+                          +----+----+
       ^                                    |
       |                              apres 30s
       |                                    |
       |            +------------+          |
       +-- succes --|  HALF-OPEN |<---------+
                    |  (1 essai) |
                    +------------+
                         |
                    echec -> retour OPEN
```

- **CLOSED** (normal) : toutes les requêtes passent. Si Redis répond → OK. Si Redis échoue 2 fois → passe en OPEN
- **OPEN** (protection) : aucune requête n'est envoyée à Redis. Lève `CircuitBreakerError` immédiatement → pas d'attente inutile
- **HALF-OPEN** (test) : après 30s, laisse passer **une seule** requête. Si elle réussit → CLOSED. Si elle échoue → retour OPEN

### Couche 3 — Dégradation gracieuse (try/except)

```python
def cache_get(key):
    try:
        return _cache_get(key)
    except (redis.ConnectionError, redis.TimeoutError, pybreaker.CircuitBreakerError):
        logger.warning("Cache indisponible (lecture %s)", key)
        return None
```

- Attrape **toutes** les exceptions possibles (réseau + circuit breaker)
- Retourne `None` → la route fait sa requête PostgreSQL normalement
- Log un warning (visible dans CloudWatch)
- L'utilisateur ne voit **rien** — pas d'erreur 500, juste un temps de réponse un peu plus long

### Scénario concret : Redis tombe

```
Requete 1 -> _cache_get -> retry 1 (timeout) -> retry 2 (timeout) -> echec n.1
Requete 2 -> _cache_get -> retry 1 (timeout) -> retry 2 (timeout) -> echec n.2
  -> Circuit breaker passe en OPEN

Requetes 3 a N (pendant 30s) -> CircuitBreakerError immediat -> return None
  -> Aucune attente, on va directement a PostgreSQL

Apres 30s -> HALF-OPEN -> une requete test
  -> Si Redis est revenu -> CLOSED (retour a la normale)
  -> Si Redis est toujours down -> OPEN pour 30s de plus
```

### Fonctions publiques vs privées

- `_cache_get`, `_cache_set`, `_cache_delete` → fonctions **privées** (préfixe `_`) avec retry + circuit breaker
- `cache_get`, `cache_set`, `cache_delete` → fonctions **publiques** qui enrobent les privées avec try/except
- Séparation nette : les décorateurs gèrent les micro-coupures, le try/except gère l'indisponibilité totale

### Configuration du client Redis

```python
redis_client = redis.from_url(
    settings.redis_url,
    decode_responses=True,    # retourne des str, pas des bytes
    socket_timeout=2,         # timeout lecture/écriture : 2 secondes
    socket_connect_timeout=2, # timeout connexion : 2 secondes
)
```

- Timeouts courts (2s) — si Redis ne répond pas en 2s, c'est qu'il y a un problème
- `decode_responses=True` — évite de manipuler des `b"..."` partout

### Analogie intégration

Supervision de connecteur dans un ESB : si un système cible ne répond plus, on ne continue pas à lui envoyer des messages (ça surcharge). On coupe (circuit breaker), on attend, on reteste. Même principe que le retry/DLQ en messagerie, mais appliqué au cache

---

## auth.py — Authentification JWT et contrôle d'accès

### Le problème

Comment savoir que la personne qui appelle l'API est bien celle qu'elle prétend être, et qu'elle a le droit de faire ce qu'elle demande ?

**La solution** : Keycloak émet des **tokens JWT** (des passeports numériques signés). L'API vérifie la signature localement, sans rappeler Keycloak à chaque requête.

### 1. oauth2_scheme — le protocole d'entrée

```python
oauth2_scheme = OAuth2AuthorizationCodeBearer(
    authorizationUrl=f"{settings.keycloak_url}/protocol/openid-connect/auth",
    tokenUrl=f"{settings.keycloak_url}/protocol/openid-connect/token",
)
```

- Dit à FastAPI : "les tokens arrivent dans le header `Authorization: Bearer <token>`"
- Configure aussi Swagger UI pour se connecter via `/docs`
- Ne vérifie **rien** — c'est juste la déclaration du schéma

### 2. _get_jwk_client() — le référentiel de clés publiques (singleton)

```python
_jwk_client: PyJWKClient | None = None

def _get_jwk_client() -> PyJWKClient:
    global _jwk_client
    if _jwk_client is None:
        _jwk_client = PyJWKClient(url)
    return _jwk_client
```

- **Singleton paresseux (lazy)** : créé au premier appel, réutilisé ensuite
- Appelle l'endpoint `/certs` de Keycloak une seule fois → récupère les clés publiques
- Analogie : récupérer le tampon officiel de la mairie une fois, puis vérifier chaque document avec ce tampon sans retourner à la mairie

### 3. get_current_user() — la vérification du passeport

3 vérifications en chaîne :

1. `get_signing_key_from_jwt(token)` → quelle clé publique a signé ce token ?
2. `jwt.decode(token, key, algorithms=["RS256"])` → signature valide ? token expiré ?
3. `payload.get("sub") is None` → y a-t-il un identifiant utilisateur ?

- Si n'importe quelle étape échoue → **401 Unauthorized**
- Si tout passe → retourne le payload (sub, email, roles...)
- `RS256` = signature asymétrique : Keycloak signe avec sa clé **privée**, l'API vérifie avec la clé **publique**

### 4. require_role() — le contrôle d'accès (RBAC)

```python
def require_role(role: str):
    def role_checker(user: dict = Depends(get_current_user)):
        roles = user.get("realm_access", {}).get("roles", [])
        if role not in roles:
            raise HTTPException(status_code=403)
        return user
    return role_checker
```

- **Fabrique de dépendances** : `require_role("restaurateur")` retourne une fonction
- Fait deux choses en chaîne : vérifie le token (401) puis vérifie le rôle (403)
- Le JWT contient les rôles dans `realm_access.roles` (ex: `["client"]`)

### Flux complet d'authentification

```
Requete avec header "Authorization: Bearer eyJhbG..."
  |
  v
oauth2_scheme -> extrait le token
  |
  v
get_current_user
  +-- _get_jwk_client() -> cle publique Keycloak (cache)
  +-- jwt.decode() -> verifie signature + expiration
  +-- sub != None -> utilisateur identifie
  |
  v
require_role("restaurateur")
  +-- realm_access.roles contient "restaurateur" ?
  |     +-- OUI -> route s'execute
  |     +-- NON -> 403 Forbidden
  |
  (si token invalide -> 401 Unauthorized)
```

### Concept : Singleton

Un objet qui n'existe qu'en **un seul exemplaire** dans toute l'application.

3 singletons dans le projet :

- `engine` (database.py) — un seul pool de connexions
- `settings` (config.py) — une seule lecture de la config
- `_jwk_client` (auth.py) — un seul appel à Keycloak pour les clés

Pattern lazy singleton :

```python
_obj = None                # pas encore créé
def _get_obj():
    global _obj
    if _obj is None:       # premier appel -> on crée
        _obj = create()
    return _obj            # appels suivants -> on réutilise
```

Analogie intégration : dans un ESB, on ne recrée pas la connexion au référentiel à chaque message. On la crée une fois au démarrage, tous les messages la partagent.

### Concept : Depends() — injection de dépendances

Au lieu que la route aille chercher ce dont elle a besoin, FastAPI le lui **livre**.

```
FastAPI recoit GET /restaurants
  |
  v
1. Lit la signature de la fonction
   -> voit db = Depends(get_db)
   -> voit user = Depends(require_role("restaurateur"))
  |
  v
2. Execute chaque Depends AVANT la route
   -> get_db() : cree session, yield la donne
   -> require_role() : verifie token + role
   -> Si un Depends echoue (401, 403) -> route ne s'execute PAS
  |
  v
3. Appelle la route avec les resultats injectes
  |
  v
4. Apres la route (finally de get_db)
   -> ferme la session automatiquement
```

- Le `yield` dans get_db = prêt avec garantie de retour (avant yield = setup, après yield = cleanup)
- Le chaînage : `require_role` → appelle `get_current_user` → appelle `oauth2_scheme`. FastAPI résout toute la chaîne automatiquement
- Analogie intégration : pré-conditions d'un flux ESB — connexion active ? auth OK ? droits suffisants ? Si une échoue, le flux ne démarre pas

---

## messaging.py — RabbitMQ (publication de tâches)

### Le rôle

Publier un message dans une queue RabbitMQ quand une commande est créée. Un worker (un seul) récupère le message et exécute la tâche (ex: envoyer un email).

### get_connection() — connexion éphémère

```python
params = pika.URLParameters(settings.rabbitmq_url)
params.connection_attempts = 1   # un seul essai, pas de retry
params.socket_timeout = 5        # 5s max d'attente
return pika.BlockingConnection(params)
```

- Connexion **AMQP** (protocole de RabbitMQ, comme HTTP est celui du web)
- Éphémère : ouvrir → publier → fermer (pas de pool, contrairement à Redis)
- `BlockingConnection` = synchrone (bloque le thread en attendant la réponse)

### publish_message() — le cycle complet

```python
connection = get_connection()          # 1. ouvre la connexion
channel = connection.channel()         # 2. cree un canal
channel.queue_declare(queue, durable)  # 3. declare la queue (idempotent)
channel.basic_publish(...)             # 4. publie le message
connection.close()                     # 5. ferme la connexion
```

- **channel** : un canal dans la connexion TCP (comme un multiplex)
- **queue_declare(durable=True)** : crée la queue si absente, ne fait rien si elle existe → idempotent
- **exchange=""** : exchange par défaut, le message va directement dans la queue nommée
- **delivery_mode=2** : message persistant (écrit sur disque, survit à un crash de RabbitMQ)
- Pas de `try/finally` ici → c'est le `try/except` dans `orders.py` qui gère l'erreur

### RabbitMQ vs Kafka — le schéma clé

```
RabbitMQ — work queue (1 message -> 1 worker)
+--------------------------------------------------+
|  Producer          Queue              Workers     |
|  orders.py  -->  [msg1][msg2][msg3]               |
|                      |     |     |                |
|                      v     v     v                |
|                   Worker  Worker  Worker          |
|                   (msg1)  (msg2)  (msg3)          |
|                                                    |
|  Chaque message est RETIRE apres consommation     |
+--------------------------------------------------+

Kafka — pub/sub (1 evenement -> N consumers)
+--------------------------------------------------+
|  Producer          Topic              Consumers   |
|  orders.py  -->  [evt1][evt2][evt3]               |
|                      |     |     |                |
|                      v     v     v                |
|                   Consumer A lit evt1,evt2,evt3   |
|                   Consumer B lit evt1,evt2,evt3   |
|                   Consumer C lit evt1,evt2,evt3   |
|                                                    |
|  Les evenements RESTENT (rejouables)              |
+--------------------------------------------------+
```

- **RabbitMQ** : courrier → 1 destinataire, message supprimé après lecture
- **Kafka** : journal → tout le monde le lit, les événements restent

### Peut-on envoyer un message RabbitMQ à plusieurs workers ?

Oui, avec un **exchange fanout** (copie le message dans plusieurs queues). Mais :
- Plus de configuration (créer l'exchange, bind chaque queue)
- Pas de rejeu (messages supprimés après lecture)
- Kafka fait ça nativement et avec le rejeu en plus

C'est pour ça qu'on utilise RabbitMQ pour les tâches simples et Kafka pour la diffusion.

### Analogie intégration

Connecteur sortant vers un broker MOM (Message-Oriented Middleware). Ouvrir connexion → déclarer la file → déposer le message → fermer. Comme un connecteur JMS dans un ESB, sauf que le protocole est AMQP au lieu de JMS.

---

## events.py — Kafka (publication d'événements)

### Le rôle

Publier un événement dans un topic Kafka quand une commande est créée. Plusieurs consumers (notification, analytics...) lisent le même événement indépendamment.

### Le producer — singleton au niveau module

```python
producer = Producer({"bootstrap.servers": settings.kafka_bootstrap_servers})
```

- Créé **une seule fois** à l'import (comme `engine` dans database.py)
- Connexion TCP **persistante** vers le broker Kafka (pas éphémère comme RabbitMQ)
- Kafka est conçu pour le haut débit → garder la connexion ouverte est important

### publish_event() — publier un événement

```python
producer.produce(
    topic=topic,           # le canal (ex: "order-events")
    key=key,               # cle de partitionnement (restaurant_id)
    value=json.dumps(event),
)
producer.flush(timeout=5)  # force l'envoi immediat (sinon reste dans un buffer)
```

- **topic** = le canal. Tous les consumers abonnés le reçoivent
- **key** = clé de partitionnement (voir schéma ci-dessous)
- **flush()** = force l'envoi immédiat. Sans ça, le message reste dans un buffer interne

### Pourquoi c'est plus court que messaging.py ?

- Connexion persistante (pas ouvrir/fermer)
- Pas de `queue_declare` (topics créés automatiquement en dev)
- Pas de `channel` (pas de notion de canal en Kafka)
- Persistant par défaut (pas besoin de `delivery_mode=2`)

### Le partitionnement — schéma clé

```
Producer (orders.py)
  |
  +-- key="roma"  -----> Partition 0 : [evt1] [evt3] [evt4] [evt6]
  |                                      |
  |                                   Consumer A (traite Roma dans l'ordre)
  |
  +-- key="sushi" -----> Partition 1 : [evt2] [evt5]
                                         |
                                      Consumer B (traite Sushi dans l'ordre)
```

**Deux garanties** :
- **Même clé = même partition** → ordre garanti par restaurant
- **Partitions différentes = parallélisme** → traitement simultané

**Le mécanisme** : `hash(key) % nb_partitions = numéro de partition`
- Déterministe : la même clé donne toujours la même partition
- `key="42"` ira toujours dans la même partition

**Pourquoi l'ordre compte** : sans ça, un consumer pourrait traiter "commande en préparation" avant "commande créée" → incohérent.

### Analogie intégration

Connecteur ESB publish-subscribe. On publie un événement sur un bus, tous les abonnés le reçoivent. La `key` c'est la clé de corrélation — regroupe les événements liés. Le partitionnement c'est un routage de flux par partenaire : chaque canal est traité indépendamment, mais l'ordre est respecté à l'intérieur.

---

## search.py — OpenSearch (recherche full-text)

### Le rôle

Index secondaire de recherche. PostgreSQL = source de vérité, OpenSearch = accélérateur spécialisé (recherche floue, scoring par pertinence, multi-champs).

### os_client — singleton HTTP

```python
os_client = OpenSearch(hosts=[settings.opensearch_url], use_ssl=False)
```

- Même pattern que le producer Kafka : créé une fois, réutilisé
- Communique en **HTTP** (pas un protocole binaire)

### ensure_index() — préparer le terrain (appelé au démarrage)

- **Idempotent** : crée l'index seulement s'il n'existe pas
- `number_of_shards=1` → un seul fragment (plus en prod)
- `number_of_replicas=0` → pas de copie (au moins 1 en prod)
- `analyzer: "standard"` → découpe en mots, minuscules, retire la ponctuation

### index_restaurant() — écrire dans l'index (upsert)

```python
os_client.index(index=INDEX_NAME, id=str(restaurant_id), body={
    "name": name,
    "address": address,
    "menu_items": " ".join(menu_items),   # ["Margherita","Calzone"] -> "Margherita Calzone"
})
```

- `id=restaurant_id` → **upsert** : met à jour si existe, crée sinon
- Appelé après chaque POST restaurant et ajout de plat

### search_restaurants() — la recherche intelligente

```python
"multi_match": {
    "query": query,
    "fields": ["name^2", "address", "menu_items"],
    "fuzziness": "AUTO",
}
```

- **multi_match** → cherche dans 3 champs à la fois
- **name^2** → le nom pèse 2x plus dans le score de pertinence
- **fuzziness="AUTO"** → tolère les fautes de frappe ("piza" → "pizza")
- Résultats triés par `_score` décroissant (plus pertinent en premier)

### Flux : écriture vs recherche

```
Ecriture (PostgreSQL = verite, OpenSearch = copie)
POST /restaurants -> INSERT PostgreSQL -> index_restaurant() -> OpenSearch

Recherche (OpenSearch seulement)
GET /search?q=pizza -> search_restaurants("pizza") -> OpenSearch
  -> retourne les restaurants tries par pertinence
  -> PostgreSQL n'est PAS appele

Desynchronisation ?
-> reindex.py reconstruit l'index depuis PostgreSQL
```

### Analogie intégration

Index de recherche secondaire dans un SI. La base métier (PostgreSQL) reste maître, l'index (OpenSearch) est un esclave spécialisé. Si l'index est corrompu, on le reconstruit depuis la source de vérité. Même principe qu'un référentiel synchronisé par un flux ETL.

---

## storage.py — S3/MinIO (stockage de fichiers)

### Le rôle

Stocker les images (photos de plats) dans un stockage objet. Pas en base (trop lourd), pas sur le disque du serveur (pas scalable, perdu si le serveur change).

### s3_client — singleton boto3

```python
s3_client = boto3.client("s3",
    endpoint_url=settings.s3_url,          # MinIO en local, S3 en prod
    aws_access_key_id="test",              # credentials MinIO dev
    aws_secret_access_key="test",          # en prod -> role IAM ou OpenBao
    config=Config(signature_version="s3v4"),
)
```

- `boto3` = bibliothèque AWS pour Python (fonctionne aussi avec MinIO)
- MinIO en dev = même API que S3, pas besoin d'AWS pour développer
- Même pattern singleton que les autres connecteurs

### Les 3 opérations CRUD

- **upload_file()** : `put_object(Bucket, Key, Body, ContentType)` → idempotent (écrase si existe)
- **get_file()** : `get_object(Bucket, Key)` → retourne `(bytes, content_type)`
- **delete_file()** : `delete_object(Bucket, Key)` → idempotent (pas d'erreur si n'existe pas)

### Stockage objet vs système de fichiers

```
Systeme de fichiers (disque)          Stockage objet (S3)
/var/images/                          Bucket "resto-images"
  restaurant-1/                         Key "menu/1/2/photo.jpg" -> bytes
    plat-2/                             Key "menu/1/3/photo.jpg" -> bytes
      photo.jpg                         Key "menu/42/1/photo.jpg" -> bytes

-> Dossiers imbriques                -> Cles plates (le "/" est juste du texte)
-> Limite a un serveur               -> Distribue, scalable, redondant
-> Perdu si le serveur tombe          -> Replique sur plusieurs datacenters
```

Pas de vrais dossiers dans S3. `"menu/1/2/photo.jpg"` est une clé plate.

### Récap des 7 connecteurs du projet

| Fichier | Service | Pattern de connexion |
|---|---|---|
| database.py | PostgreSQL | Pool (engine singleton) |
| cache.py | Redis | Singleton + retry + circuit breaker |
| auth.py | Keycloak | Singleton lazy (JWKS) |
| messaging.py | RabbitMQ | Connexion éphémère |
| events.py | Kafka | Producer singleton |
| search.py | OpenSearch | Client HTTP singleton |
| storage.py | S3/MinIO | Client boto3 singleton |

### Analogie intégration

Connecteur vers un GED (Gestion Électronique de Documents). On dépose un fichier avec un identifiant, on le récupère avec cet identifiant. L'API est la même quel que soit le stockage derrière (MinIO local, S3 AWS, compatible S3 d'un autre cloud).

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

## Dockerfile.prod — Empaqueter l'API en conteneur

### Multi-stage build : deux étapes

```
Stage 1 (builder)                    Stage 2 (finale)
+-------------------------------+    +-------------------------------+
| python:3.11-slim              |    | python:3.11-slim              |
| + uv (outil de build)        |    | + code + dependances          |
| + dependances                 | -> | + user non-root "resto"       |
| + code source                 |    | + healthcheck                 |
| + fichiers temporaires        |    |                               |
|                               |    | PAS de uv                    |
| ~500 Mo                       |    | PAS de fichiers de build      |
+-------------------------------+    | ~200 Mo                       |
  jetee apres le build               +-------------------------------+
```

### Stage 1 — builder (installer les dépendances)

```dockerfile
FROM python:3.11-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
```

- Image Python légère (`slim` ~150 Mo vs ~900 Mo full)
- Copie `uv` depuis l'image officielle (multi-stage import)

```dockerfile
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src/ src/
RUN uv sync --frozen --no-dev
```

- **En deux temps** pour le cache Docker : si le code change mais pas les dépendances, la première couche est réutilisée
- `--frozen` → lockfile exact (reproductible)
- `--no-dev` → pas pytest, etc.

### Stage 2 — image finale (légère et sécurisée)

```dockerfile
FROM python:3.11-slim
RUN groupadd -r resto && useradd -r -g resto resto
COPY --from=builder /app /app
USER resto
```

- Nouvelle image propre (uv pas copié, fichiers de build pas copiés)
- Utilisateur **non-root** `resto` → si l'app est compromise, pas de droits root
- `COPY --from=builder` → copie seulement le résultat du stage 1

### Healthcheck

```dockerfile
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3
    CMD python -c "urllib.request.urlopen('http://localhost:8000/health')"
```

- Docker vérifie toutes les 30s que l'app répond sur `/health`
- 3 échecs → conteneur marqué `unhealthy`
- `start-period=10s` → laisse le temps à l'app de démarrer

### Analogie intégration

Packager un livrable d'intégration : compiler dans un environnement de build, copier uniquement le résultat en production. Pas d'outils de dev en prod, pas de droits inutiles — principe du moindre privilège.

---

## ci.yml — Pipeline CI/CD (GitHub Actions)

### Déclencheur

- Push sur `master` ou PR vers `master` → le pipeline se lance
- Une PR lance les tests mais **pas** le deploy

### Job 1 : test — vérifier le code

```
Services demandes par le job :
  +-- PostgreSQL (resto_db_test)   port 5432
  +-- Redis                         port 6379

Steps :
  1. checkout        -> recupere le code
  2. setup-uv        -> installe uv
  3. uv sync         -> installe les dependances
  4. ruff check      -> lint (style + erreurs)
  5. pip-audit       -> vulnerabilites dans les dependances
  6. pytest          -> tests unitaires + integration
```

- GitHub Actions démarre de vrais conteneurs PostgreSQL/Redis (comme un mini Docker Compose)
- 3 niveaux de vérification : style (ruff) → sécurité (pip-audit) → fonctionnel (pytest)

### Job 2 : build — construire l'image Docker

- `needs: test` → s'exécute seulement si les tests passent
- Construit l'image et la push sur **GHCR** (GitHub Container Registry)
- 2 tags : `latest` + SHA du commit (pour revenir en arrière)

### Job 3 : deploy — déployer sur AWS

- `needs: test` + `if: master && push` → seulement sur un push sur master, pas sur une PR
- Build avec `Dockerfile.prod` (multi-stage, non-root)
- Push vers **ECR** (AWS Container Registry)
- `aws ecs update-service --force-new-deployment` → ECS télécharge la nouvelle image

### Flux complet

```
git push master
  |
  v
Job "test"
  +-- ruff (lint) + pip-audit (securite) + pytest (tests)
  |
  +-- ECHEC -> stop
  +-- SUCCES v
              |
  +-----------+-----------+
  |                       |
  v                       v
Job "build"           Job "deploy"
(push GHCR)           (seulement master)
                          |
                          v
                      push ECR + ecs update-service
                      -> ECS deploie la nouvelle image
```

### Analogie intégration

Pipeline d'intégration continue — chaque étape valide le livrable avant de le promouvoir. Si une échoue, on bloque la suite. Le deploy vers la prod n'est possible que depuis la branche principale.

---

## ecs.tf — Déploiement AWS (Infrastructure as Code)

### 4 ressources Terraform

**1. CloudWatch Log Group** — où vont les logs
- Les logs du middleware `log_requests` arrivent ici
- `retention_in_days = 7` → supprimés après 7 jours

**2. ECS Cluster** — regroupement logique de services

**3. ECS Task Definition** — la recette du conteneur

```
task_definition :
  +-- FARGATE (serverless, AWS gere les serveurs)
  +-- cpu: 256 (0.25 vCPU), memory: 512 Mo
  +-- image : depuis ECR (poussee par le CI)
  +-- portMappings : expose port 8000
  +-- environment :
  |     DATABASE_URL -> endpoint RDS (module.database.endpoint)
  |     REDIS_URL    -> endpoint ElastiCache (module.cache.endpoint)
  +-- logConfiguration -> CloudWatch
  +-- healthCheck -> /health (meme que le Dockerfile)
```

- Les env vars sont construites avec les endpoints des autres modules Terraform
- config.py les lit → même app en AWS sans changer le code

**4. ECS Service** — comment faire tourner le conteneur

- `desired_count = 1` → un conteneur (l'autoscaling peut en ajouter)
- `subnets` → dans quels sous-réseaux
- `security_groups` → les règles firewall (security.tf)
- `load_balancer` → l'ALB distribue le trafic vers le(s) conteneur(s)

### Schéma global AWS

```
Internet
  |
  v
ALB (load balancer) -- port 443 (HTTPS)
  |
  v
ECS Service (Fargate)
  +-- Task 1 (conteneur resto-api) -- port 8000
  |     +-- env: DATABASE_URL -> RDS
  |     +-- env: REDIS_URL -> ElastiCache
  |     +-- logs -> CloudWatch
  |
  +-- Task 2 (si autoscaling) -- port 8000
```

Equivalent cloud de Docker Compose + Nginx, mais managé par AWS.

### Analogie intégration

Déploiement déclaratif — tu décris **ce que tu veux** (1 conteneur, 256 CPU, connecté à telle base), pas comment le faire. Terraform traduit en appels API AWS. Même principe qu'un flux déclaratif dans un ESB.

---

## security.tf — Règles firewall AWS (Security Groups)

### Le principe

En cloud, tout est ouvert par défaut. Les Security Groups = firewalls virtuels autour de chaque composant, pour dire **qui peut parler à qui**.

### 4 Security Groups chaînés en cascade

```
Internet
  |
  | port 443 + 80 (HTTPS/HTTP)
  v
+------------------+
| SG: resto-alb    |  <- accepte tout le monde (0.0.0.0/0)
| (load balancer)  |
+------------------+
  |
  | port 8000 (seulement depuis SG alb)
  v
+------------------+
| SG: resto-api    |  <- accepte UNIQUEMENT le trafic du SG alb
| (conteneur ECS)  |
+------------------+
  |                 |
  | port 5432       | port 6379
  v                 v
+-----------+  +-----------+
| SG: db    |  | SG: cache |  <- acceptent UNIQUEMENT le trafic du SG api
| (RDS)     |  | (Redis)   |
+-----------+  +-----------+
```

### La clé : référencer un SG, pas une IP

```hcl
# SG de l'API : port 8000, seulement depuis le SG de l'ALB
ingress {
    from_port       = 8000
    security_groups = [aws_security_group.alb.id]   # pas une IP !
}
# SG de la DB : port 5432, seulement depuis le SG de l'API
ingress {
    from_port       = 5432
    security_groups = [aws_security_group.api.id]   # pas une IP !
}
```

- Seul l'ALB peut parler à l'API (pas Internet directement)
- Seule l'API peut parler à PostgreSQL et Redis
- Même en connaissant l'IP de la DB → bloqué

### Ingress vs Egress

- **ingress** = trafic entrant (qui peut me parler ?) → restrictif
- **egress** = trafic sortant (à qui je peux parler ?) → ouvert (`0.0.0.0/0`)
- `0.0.0.0/0` en ingress = seulement sur l'ALB (point d'entrée public)

### Analogie intégration

Principe du **moindre privilège** appliqué au réseau. Dans un ESB, on ne donne pas accès à la base à tous les flux — seulement ceux qui en ont besoin. Chaque maillon ne voit que ses voisins directs.

---

## models.py — Les tables PostgreSQL en Python

### Le rôle

Contrat entre Python et la base de données. Chaque classe = une table, chaque attribut = une colonne.

### OrderStatus — machine à états (enum)

```python
class OrderStatus(enum.Enum):
    pending = "pending"
    confirmed = "confirmed"
    preparing = "preparing"
    ready = "ready"
    delivered = "delivered"
    cancelled = "cancelled"
```

- PostgreSQL crée un **type SQL dédié** (pas juste un VARCHAR)
- La base refuse toute valeur hors liste → validation au niveau DB

### Les 3 tables et leurs relations

```
restaurants (1)
  |
  +--< menu_items (N)     "un restaurant a plusieurs plats"
  |     +-- restaurant_id -> restaurants.id (FK)
  |     +-- image_key -> cle S3 (storage.py)
  |
  +--< orders (N)          "un restaurant a plusieurs commandes"
        +-- restaurant_id -> restaurants.id (FK)
        +-- status -> enum (machine a etats)
```

### Points clés par colonne

- **`primary_key=True`** → clé primaire, auto-incrémentée
- **`ForeignKey("restaurants.id")`** → PostgreSQL refuse un `restaurant_id` inexistant (intégrité référentielle)
- **`server_default=func.now()`** → c'est PostgreSQL qui génère la date, pas Python (cohérence si plusieurs instances)
- **`Numeric(10, 2)`** → 10 chiffres, 2 décimales (prix, pas de float imprécis)
- **`Mapped[str | None]`** → nullable (`image_key` — un plat peut ne pas avoir de photo)
- **`default=OrderStatus.pending`** → côté Python, status par défaut. C'est pourquoi `OrderCreate` n'a pas de champ status

### relationship — raccourcis Python, pas des colonnes SQL

```python
menu_items: Mapped[list["MenuItem"]] = relationship(back_populates="restaurant")
```

- **Pas de colonne** `menu_items` en base ! C'est un raccourci pour naviguer : `restaurant.menu_items`
- `back_populates` = lien bidirectionnel (`restaurant.menu_items` et `menu_item.restaurant`)
- SQLAlchemy fait le JOIN automatiquement derrière

### Correspondance Python / SQL

| Python (models.py) | PostgreSQL |
|---|---|
| `class Restaurant(Base)` | `CREATE TABLE restaurants` |
| `Mapped[int]` + `primary_key` | `id SERIAL PRIMARY KEY` |
| `Mapped[str]` + `String(100)` | `VARCHAR(100) NOT NULL` |
| `Mapped[str \| None]` | `VARCHAR NULL` |
| `ForeignKey("restaurants.id")` | `REFERENCES restaurants(id)` |
| `Enum(OrderStatus)` | `CREATE TYPE orderstatus AS ENUM (...)` |
| `server_default=func.now()` | `DEFAULT now()` |
| `relationship(...)` | rien en SQL |

### Analogie intégration

Modèle de données canonique — la structure partagée entre tous les flux. Les ForeignKey sont des contrats d'intégrité (contrôles de référentiel). Alembic gère l'évolution de ce modèle dans le temps, comme un versionning de contrat d'interface.

---

## health.py — Check de santé de l'API

### Le rôle

Vérifier que l'API et ses dépendances (PostgreSQL, Redis) fonctionnent. Appelé par Docker, l'ALB, Prometheus et les tests E2E.

### Deux vérifications

- **PostgreSQL** : `db.execute(text("SELECT 1"))` → la requête SQL la plus simple
- **Redis** : `redis_client.ping()` → Redis répond PONG si vivant

### Logique de réponse

- Tout OK → `200 {"status": "ok", "checks": {"postgres": "ok", "redis": "ok"}}`
- Un service down → `503 {"status": "degraded", ...}`
- 503 = l'ALB arrête d'envoyer du trafic vers ce conteneur

### Jauge Prometheus

```python
health_gauge = Gauge("app_dependency_up", "...", ["dependency"])
health_gauge.labels(dependency="postgres").set(1)  # ou 0 si ko
```

- `Gauge` = métrique qui monte ou descend (1=ok, 0=ko)
- Prometheus scrape `/metrics` → Grafana affiche l'état des dépendances

### Qui appelle /health ?

```
Docker    -> HEALTHCHECK 30s -> 3 echecs = unhealthy
ALB       -> health check 30s -> unhealthy = retire du load balancer
ECS       -> unhealthy -> remplace le conteneur
Prometheus -> scrape /metrics -> Grafana dashboard
Tests E2E -> curl /health -> API prete ?
```

### Analogie intégration

Ping de supervision dans un ESB. On vérifie que chaque connecteur répond avant de dire que le flux est opérationnel. Si un composant est down, on le signale en mode dégradé.

---

## Workers — les consommateurs de messages/événements

3 processus séparés de l'API, chacun dans son propre conteneur/terminal. Écoutent en boucle infinie.

### Schéma global

```
POST /orders (orders.py)
  |
  +-- RabbitMQ (queue "order_created")
  |         |
  |     worker.py            <- 1 seul worker lit le message
  |         +-- envoie un email (SMTP/MailHog)
  |         +-- basic_ack -> message supprime
  |
  +-- Kafka (topic "order-events")
            |
        +---+---+
        |       |
  notification  analytics     <- 2 consumers lisent le MEME evenement
  _worker.py    _worker.py
  (email)       (log/stats)
```

### worker.py — RabbitMQ consumer

- `basic_qos(prefetch_count=1)` → un seul message à la fois (pas de surcharge)
- `start_consuming()` → boucle infinie, attend les messages
- Callback : parse JSON → envoie email SMTP → `basic_ack`
- **Sans `basic_ack`**, RabbitMQ renverrait le message à un autre worker

### notification_worker.py — Kafka consumer (emails)

```python
consumer = Consumer({
    "group.id": "notification-service",
    "auto.offset.reset": "earliest",
})
consumer.subscribe(["order-events"])
while True:
    msg = consumer.poll(timeout=1.0)
```

- `group.id` → Kafka track l'offset. Au redémarrage, reprend là où il s'est arrêté
- `auto.offset.reset = "earliest"` → premier démarrage = lire depuis le début
- `poll(timeout=1.0)` → attend 1s max, permet au Ctrl+C de fonctionner
- Filtre par `event.get("type") == "order_created"` (un topic peut contenir plusieurs types)
- `consumer.close()` dans `finally` → commit l'offset proprement

### analytics_worker.py — Kafka consumer (statistiques)

- Quasi identique, sauf `group.id = "analytics-service"` (différent !)
- group.id différent = Kafka livre les mêmes événements aux deux consumers indépendamment
- En prod → écriture dans un data warehouse au lieu d'un simple print

### RabbitMQ vs Kafka dans le code

| | worker.py (RabbitMQ) | Kafka workers |
|---|---|---|
| Écoute | `start_consuming()` (callback) | `while True: poll()` (boucle) |
| Acquittement | `basic_ack` explicite | Commit d'offset automatique |
| Redémarrage | Message renvoyé | Reprend au dernier offset |

### Analogie intégration

Sous-flux consommateurs dans une architecture EDA (Event-Driven). L'API est le producteur (fire-and-forget), les workers traitent en asynchrone. Découplage producteur/consommateur — l'API reste rapide car elle ne fait pas le travail lourd elle-même.
