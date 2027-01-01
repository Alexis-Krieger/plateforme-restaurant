# Notes consolidation — Backend Services

Fichiers de la couche services : cache, auth, messaging, events, search, storage, models, workers, scheduler, reindex, logging.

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

---

## logging_config.py — Logs structurés JSON

Tous les logs de l'application en format JSON, pour que Loki/Grafana puissent filtrer et agréger.

```
Texte brut :  "2025-01-01 ERROR commande 42 échouée"     --> comment filtrer ?
JSON :        {"time":"2025-01-01","level":"ERROR","order_id":42}  --> level="ERROR" AND order_id=42
```

- `StreamHandler(sys.stdout)` — logs sur stdout (pas stderr). Docker capture stdout pour Loki
- `root.handlers.clear()` puis `addHandler` — remplace tous les handlers par le nôtre. Un seul pipeline
- `uvicorn.access` --> `propagate=False` — coupe les logs de requêtes Uvicorn pour éviter les doublons
- `uvicorn.error` --> `propagate=True` — les erreurs Uvicorn remontent dans notre handler JSON

### Analogie intégration

Comme un format de log normé dans un flux Pentaho — chaque ligne a les mêmes champs, les outils d'analyse peuvent les exploiter.

---

## scheduler.py — Ordonnanceur de tâches batch

Cron interne — processus permanent qui exécute des jobs selon un planning (APScheduler).

| Job | Planning | Action |
|---|---|---|
| purge_old_orders | Tous les jours à 3h | Supprime commandes livrées > 30 jours |
| reindex_all | Toutes les 6h | Reconstruit l'index OpenSearch |

- `SessionLocal()` — ouvre sa propre session DB (batch, pas de Depends FastAPI)
- `delete(Order).where(...)` — une seule requête SQL, pas de boucle Python
- `finally: db.close()` — fermeture garantie même en cas d'erreur
- `BlockingScheduler` — boucle infinie, tourne dans son propre conteneur/terminal
- `KeyboardInterrupt` (Ctrl+C) l'arrête proprement

### Analogie intégration

Ordonnanceur de batch — équivalent d'un cron Unix ou d'un scheduler Control-M/Talend.

---

## reindex.py — Resynchronisation OpenSearch

Script de rattrapage : reconstruit l'index de recherche depuis la source de vérité (PostgreSQL).

```
PostgreSQL  -->  reindex.py  -->  OpenSearch
(source de vérité)              (index secondaire)
```

- `ensure_index()` — crée l'index s'il n'existe pas (idempotent)
- Boucle sur tous les restaurants --> récupère les plats --> `index_restaurant()` (upsert)
- Rejouable : l'exécuter 2 fois donne le même résultat (idempotent via upsert)
- Utilisé quand l'index est désynchronisé (crash OpenSearch, bug d'indexation, migration)

### Analogie intégration

Job de resynchronisation — recharger un référentiel secondaire depuis la source primaire.
