# Plateforme Restaurant

[![CI](https://github.com/Alexis-Krieger/plateforme-restaurant/actions/workflows/ci.yml/badge.svg)](https://github.com/Alexis-Krieger/plateforme-restaurant/actions/workflows/ci.yml)

Plateforme de commande de restaurants construite en **20 phases progressives**, de l'API REST jusqu'au déploiement cloud.

Projet de formation DevSecOps — chaque phase ajoute un composant d'infrastructure réel, intégré au précédent.

## Architecture

```
Client (navigateur)
  │
  ├── Frontend React / TypeScript (Nginx)
  │
  └── API REST (FastAPI / Python)
        ├── PostgreSQL 18      ← source de vérité
        ├── Redis 7.4          ← cache (retry + circuit breaker)
        ├── Keycloak 26        ← authentification OAuth2 / JWT
        ├── OpenSearch 2.19    ← recherche full-text
        ├── RabbitMQ 4         ← messagerie asynchrone
        ├── Kafka 4.0          ← bus d'événements
        ├── S3Mock             ← stockage objet (photos)
        ├── Prometheus         ← métriques
        ├── Grafana            ← dashboard observabilité + analytics
        ├── OpenBao            ← gestion des secrets
        │
        ├── Pipeline Data
        │     ├── Airflow        ← orchestration DAG
        │     ├── dlt            ← extract-load incrémental
        │     ├── dbt            ← transform SQL (staging → marts)
        │     └── ClickHouse     ← data warehouse colonne (OLAP)
        │
        └── Infrastructure AWS (Terraform)
              ├── VPC            ← réseau isolé (2 AZ, 4 subnets)
              ├── RDS            ← PostgreSQL managé
              ├── ElastiCache    ← Redis managé
              ├── ECR            ← registry Docker privé
              └── Secrets Manager ← credentials chiffrés
```

## Stack technique

| Couche | Technologies |
|--------|-------------|
| **Backend** | Python 3.11, FastAPI, SQLAlchemy 2, Alembic, psycopg3 |
| **Frontend** | React, TypeScript, Vite |
| **Base de données** | PostgreSQL 18 |
| **Cache** | Redis 7.4 (cache-aside, retry, circuit breaker) |
| **Auth** | Keycloak 26, OAuth2/OIDC, PyJWT |
| **Recherche** | OpenSearch 2.19 |
| **Messagerie** | RabbitMQ 4 (tâches), Kafka 4.0 (événements) |
| **Stockage** | S3Mock (photos menu) |
| **Observabilité** | Prometheus, Grafana, logs JSON structurés |
| **Secrets** | OpenBao (HashiCorp Vault fork) |
| **Conteneurisation** | Docker, Docker Compose |
| **Orchestration** | Kubernetes (minikube) |
| **Réseau** | Nginx reverse proxy, TLS (mkcert), rate limiting |
| **CI/CD** | GitHub Actions, GHCR |
| **Data Engineering** | dlt, dbt, Airflow, ClickHouse, DuckDB |
| **IaC** | Terraform, AWS (VPC, RDS, ElastiCache, ECR, Secrets Manager) |
| **Qualité** | pytest, ruff, pip-audit |

## Les 20 phases

| # | Phase | Concepts clés |
|---|-------|--------------|
| 1 | **API REST + PostgreSQL** | CRUD, ORM, migrations Alembic |
| 2 | **Frontend React** | TypeScript, Vite, connecteur API |
| 3 | **Authentification** | Keycloak, OAuth2, JWT, RBAC |
| 4 | **Cache Redis** | Cache-aside, invalidation, TTL |
| 5 | **Stockage objet S3** | Upload multipart, proxy binaire |
| 6 | **Messagerie RabbitMQ** | Publish/subscribe, worker, ack |
| 7 | **Événements Kafka** | Topics, consumer groups, analytics |
| 8 | **Recherche OpenSearch** | Full-text, fuzzy, scoring |
| 9 | **Ordonnancement** | APScheduler, purge, réindexation |
| 10 | **Conteneurisation** | Dockerfile, Compose, 12+ services |
| 11 | **Kubernetes** | Deployments, Services, StatefulSet, Ingress |
| 12 | **Réseau** | DNS, TLS, reverse proxy, security headers |
| 13 | **Secrets** | OpenBao, injection au démarrage |
| 14 | **Observabilité** | Logs JSON, Prometheus, Grafana, health checks |
| 15 | **Résilience** | Retry (tenacity), circuit breaker (pybreaker), timeouts |
| 16 | **CI/CD** | GitHub Actions, lint, audit CVE, build Docker, GHCR |
| 17 | **Data Engineering** | dlt (extract-load), dbt (transform), DuckDB, Airflow |
| 18 | **Data Warehouse** | ClickHouse (colonne), Grafana dashboards, alerting métier |
| 19 | **Terraform** | IaC, AWS VPC, RDS, ElastiCache, ECR, modules Terraform |
| 20 | **Cloud AWS** | Déploiement ECS (à venir) |

## Lancer en local

### Prérequis

- Docker Desktop
- Git

### Démarrage

```bash
git clone git@github.com:Alexis-Krieger/plateforme-restaurant.git
cd plateforme-restaurant
docker compose up -d
```

L'API est disponible sur `http://localhost:8000`, le frontend sur `http://localhost:80`.

### Développement (sans Docker)

```bash
# Backend
cd backend
uv sync
uv run resto-api              # API sur http://localhost:8000

# Frontend
cd frontend
npm install
npm run dev                    # Dev server sur http://localhost:5173

# Tests
cd backend
uv run pytest tests/ -v        # 32 tests
uv run ruff check src/ tests/  # Lint
uv run pip-audit               # Audit sécurité
```

## Pipeline CI/CD

Chaque push déclenche automatiquement :

```
Lint (ruff) → Audit sécurité (pip-audit) → Tests (pytest) → Build Docker → Push GHCR
```

## Documentation

- [`docs/progression.md`](docs/progression.md) — suivi des 20 phases
- [`docs/architecture-c4.md`](docs/architecture-c4.md) — diagrammes C4 (Mermaid)
- [`docs/phases/`](docs/phases/) — détail de chaque phase (objectifs, erreurs, apprentissages)

## Licence

Projet de formation — usage personnel et éducatif.
