# Architecture technique — État actuel

Plateforme de commande de restaurants distribuée. Ce document décrit le système tel qu'il est aujourd'hui, pas comment on y est arrivé (voir `docs/phases/` pour l'historique).

## Vue d'ensemble

Un client commande via une app React. L'API FastAPI traite la requête, stocke en PostgreSQL, cache dans Redis, publie des événements vers RabbitMQ (tâches) et Kafka (notifications + analytics), indexe dans OpenSearch (recherche). Un pipeline data extrait les données vers ClickHouse pour le reporting. Le tout se déploie en local (Docker Compose) ou sur AWS (ECS Fargate via Terraform).

## Carte des fichiers backend

### Cœur applicatif

| Fichier | Rôle | Dépend de | Appelé par |
|---|---|---|---|
| `main.py` | Orchestrateur — setup FastAPI, middlewares, include routers | `routers/*`, `search`, `logging_config` | Uvicorn (point d'entrée) |
| `config.py` | Configuration centralisée — lit env vars + OpenBao | `hvac` (OpenBao) | Tous les modules |
| `database.py` | Connexion PostgreSQL — engine, session, `get_db()` | `config` | Routers, scheduler |
| `models.py` | Modèles SQLAlchemy — Restaurant, MenuItem, Order | `database` (Base) | Routers |
| `schemas.py` | Contrats d'échange Pydantic — Create (entrée) / Read (sortie) | `models` (OrderStatus) | Routers |

### Routers (routes HTTP)

| Fichier | Routes | Auth | Dépendances |
|---|---|---|---|
| `routers/restaurants.py` | `POST /restaurants`, `GET /restaurants`, `GET /restaurants/{id}`, `POST /restaurants/{id}/menu-items`, `GET /restaurants/{id}/menu-items` | restaurateur (POST) | cache, search, auth |
| `routers/orders.py` | `POST /orders`, `GET /orders`, `GET /orders/{id}`, `PATCH /orders/{id}` | client (POST), restaurateur (PATCH) | messaging, events, auth |
| `routers/health.py` | `GET /health` | aucune | database, cache (ping) |
| `routers/search.py` | `GET /search?q=...` | aucune | search |
| `routers/images.py` | `POST /menu-items/{id}/photo`, `GET /images/{path}` | restaurateur (POST) | storage |

### Connecteurs (services externes)

| Fichier | Service | Pattern | Résilience |
|---|---|---|---|
| `auth.py` | Keycloak (OAuth2/JWT) | Vérifie le token avec la clé publique JWKS, cachée en mémoire | 401 si Keycloak down |
| `cache.py` | Redis | Cache-aside (get/set/delete) avec TTL 300s | Circuit breaker (2 fails → open 30s) + retry backoff + dégradation gracieuse (retourne None) |
| `messaging.py` | RabbitMQ | Work queue — un message consommé par un seul worker | Connexion éphémère, timeout 5s, dégradation (log warning) |
| `events.py` | Kafka | Pub/sub — un événement lu par N consumers | Producer singleton, flush timeout 5s, dégradation (log warning) |
| `search.py` | OpenSearch | Index secondaire — écriture à la création, recherche multi_match fuzzy | Dégradation (log warning, index créé au premier appel) |
| `storage.py` | S3 (S3Mock en dev) | Stockage objet — upload/get/delete par clé | - |

### Workers (processus séparés)

| Fichier | Consomme | Produit | Rôle |
|---|---|---|---|
| `worker.py` | RabbitMQ (`order_created`) | Email (SMTP) | Envoie un email de confirmation de commande |
| `notification_worker.py` | Kafka (`order-events`, group: notification) | Email (SMTP) | Notifications temps réel |
| `analytics_worker.py` | Kafka (`order-events`, group: analytics) | Logs | Enregistre les événements pour analyse |
| `scheduler.py` | Cron interne (APScheduler) | SQL + REST | Purge commandes anciennes (3h) + réindexation OpenSearch (6h) |

## Flux d'une requête : GET /restaurants

```
Client HTTP
  │
  ▼
FastAPI (main.py)
  │ middleware log_requests → log JSON
  ▼
routers/restaurants.py :: list_restaurants()
  │
  ├── cache_get("restaurants:all")
  │     ├── HIT → retourne directement (pas de DB)
  │     └── MISS ↓
  │
  ├── db.query(Restaurant).all()     ← PostgreSQL
  │
  ├── cache_set("restaurants:all")   ← Redis (TTL 300s)
  │
  └── return JSON (via schema RestaurantRead)
```

## Flux d'une commande : POST /orders

```
Client HTTP (token JWT)
  │
  ▼
auth.py :: require_role("client")    ← vérifie le JWT + rôle
  │
  ▼
routers/orders.py :: create_order()
  │
  ├── db.add(Order) + db.commit()    ← PostgreSQL (source de vérité)
  │
  ├── publish_message("order_created", {...})
  │     └── RabbitMQ → worker.py → email SMTP
  │
  ├── publish_event("order-events", {...})
  │     ├── Kafka → notification_worker.py → email SMTP
  │     └── Kafka → analytics_worker.py → logs
  │
  └── return JSON (statut: pending)
```

## Flux data (pipeline ELT)

```
PostgreSQL (OLTP)                    ClickHouse (OLAP)
  │                                       ▲
  │  dlt (extract-load incrémental)       │  dbt (transform SQL)
  │  curseur: created_at                  │  staging → marts
  └──────────────────────────────────►raw──┘
                                          │
                                     Grafana (dashboard)
                                     3 panels : CA, commandes/jour, KPIs
```

Orchestré par **Airflow** (DAG quotidien, 3 étapes : dlt → dbt run → dbt test).

## Infrastructure

### Local (Docker Compose)

```
compose.yaml → 12+ services
  ├── api (FastAPI)           :8000
  ├── frontend (React/Nginx)  :80
  ├── postgres                :5432
  ├── redis                   :6379
  ├── keycloak                :8080
  ├── opensearch              :9200
  ├── rabbitmq                :5672
  ├── kafka                   :9092
  ├── s3mock                  :9090
  ├── mailhog                 :1025
  ├── prometheus              :9090
  ├── grafana                 :3000
  └── openbao                 :8200
```

### Cloud (Terraform → AWS)

```
infra/
  ├── main.tf          → Provider + 3 modules
  ├── ecs.tf           → ECS Fargate (cluster, task, service)
  ├── alb.tf           → ALB (load balancer, target group, listener)
  ├── iam.tf           → Rôle IAM pour ECS
  ├── security.tf      → 4 Security Groups (ALB → API → DB/Cache)
  ├── ecr.tf           → Registry Docker privé
  ├── secrets.tf       → Secrets Manager
  ├── monitoring.tf    → Dashboard CloudWatch + alarmes SNS
  ├── autoscaling.tf   → Target Tracking CPU 70% (1-3 tâches)
  ├── modules/vpc/     → VPC, subnets, IGW
  ├── modules/database/ → RDS PostgreSQL 16
  └── modules/cache/   → ElastiCache Redis
```

### CI/CD (GitHub Actions)

```
Push master
  │
  ├── Job: test
  │     ├── Lint (ruff)
  │     ├── Audit (pip-audit)
  │     └── Tests (pytest + PostgreSQL + Redis)
  │
  ├── Job: build (après test)
  │     └── Build Docker → Push GHCR
  │
  └── Job: deploy (après test, en parallèle de build)
        ├── Login ECR
        ├── Build Dockerfile.prod → Push ECR
        └── Force new deployment ECS
```

## Décisions techniques

### Pourquoi FastAPI (pas Django) ?

FastAPI est léger et explicite : chaque dépendance est déclarée avec `Depends()`, chaque schéma est un contrat Pydantic typé. Django embarque un ORM, un admin, un système de templates — utile pour un site web classique, mais ici on construit une API pure. FastAPI est aussi async-ready et a une doc Swagger automatique.

### Pourquoi RabbitMQ ET Kafka ?

Deux patterns différents :
- **RabbitMQ** = work queue — un message est consommé par **un seul** worker (traitement de commande, envoi d'email). Le message disparaît après consommation.
- **Kafka** = pub/sub — un événement est lu par **plusieurs** consumers indépendants (notification ET analytics). L'événement reste stocké (rétention configurable).

En intégration : RabbitMQ = flux point-à-point, Kafka = bus d'événements partagé.

### Pourquoi ClickHouse (pas PostgreSQL pour l'analytics) ?

PostgreSQL est optimisé pour les transactions (OLTP) : lire/écrire une ligne à la fois, vite. ClickHouse est optimisé pour l'analytique (OLAP) : scanner des millions de lignes, agréger, compter. Le stockage en colonnes permet de ne lire que les colonnes nécessaires (ex: seulement `total` pour calculer le CA, sans charger `customer_name`).

### Pourquoi un circuit breaker sur Redis ?

Sans circuit breaker, si Redis tombe, chaque requête attend le timeout (2s) avant d'échouer → l'API devient lente pour tout le monde. Le circuit breaker coupe après 2 échecs et arrête d'essayer pendant 30s → l'API reste rapide, elle utilise juste la DB directement.

### Pourquoi un user non-root dans Docker ?

Si un attaquant exploite une faille dans l'API, il se retrouve avec les droits de l'utilisateur `resto` — pas de `root`. Il ne peut pas installer de paquets, modifier le système, ou pivoter vers d'autres conteneurs. C'est le principe de moindre privilège appliqué au conteneur.
