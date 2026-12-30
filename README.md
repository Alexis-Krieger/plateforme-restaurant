# Plateforme Restaurant

[![CI/CD](https://github.com/Alexis-Krieger/plateforme-restaurant/actions/workflows/ci.yml/badge.svg)](https://github.com/Alexis-Krieger/plateforme-restaurant/actions/workflows/ci.yml)

Plateforme de commande de restaurants **distribuée**, construite de zéro en **20 phases progressives** — de l'API REST jusqu'au déploiement cloud AWS avec CI/CD automatisé.

> Projet de formation DevSecOps. Chaque phase ajoute un composant d'infrastructure réel (cache, messagerie, secrets, monitoring…) intégré au précédent, avec les patterns de production : retry, circuit breaker, dégradation gracieuse, logs structurés, auto-scaling.

## Compétences démontrées

| Domaine | Technologies | Concepts |
|---------|-------------|----------|
| **Backend** | Python, FastAPI, SQLAlchemy, Alembic | API REST, ORM, migrations, validation Pydantic |
| **Frontend** | React, TypeScript, Vite | SPA, routage, connecteur API, auth OIDC |
| **Base de données** | PostgreSQL 18 | Modélisation, moindre privilège, requêtes SQL |
| **Cache** | Redis 7.4 | Cache-aside, invalidation, TTL, retry + circuit breaker |
| **Auth & Sécurité** | Keycloak 26, OAuth2, JWT, OpenBao | RBAC, OIDC, injection de secrets, moindre privilège |
| **Messagerie** | RabbitMQ 4, Kafka 4.0 | Publish/subscribe, consumer groups, événements |
| **Recherche** | OpenSearch 2.19 | Full-text, fuzzy matching, scoring |
| **Conteneurisation** | Docker, Docker Compose | Multi-stage build, user non-root, health checks |
| **Orchestration** | Kubernetes (minikube) | Deployments, StatefulSet, Services, Ingress, scaling |
| **Réseau** | Nginx, TLS, DNS | Reverse proxy, security headers, rate limiting |
| **Observabilité** | Prometheus, Grafana, CloudWatch | Métriques, logs JSON, dashboards, alertes |
| **Résilience** | tenacity, pybreaker | Retry backoff, circuit breaker, timeouts, fallback |
| **CI/CD** | GitHub Actions, GHCR, ECR | Lint, audit CVE, tests, build Docker, déploiement auto |
| **Data Engineering** | dlt, dbt, Airflow, ClickHouse | Pipeline ELT, transform SQL, orchestration DAG |
| **IaC & Cloud** | Terraform, AWS (ECS, ALB, RDS, VPC…) | Modules, state, auto-scaling, monitoring cloud |

## Architecture

```
                        Internet
                           │
                    ┌──────▼──────┐
                    │     ALB     │  ← Load Balancer (HTTP)
                    └──────┬──────┘
                           │
              ┌────────────▼────────────┐
              │    ECS Fargate (AWS)    │  ← Conteneur managé, auto-scaling 1-3
              │                         │
              │   API REST (FastAPI)    │
              └──┬────┬────┬────┬──────┘
                 │    │    │    │
    ┌────────────┘    │    │    └────────────┐
    ▼                 ▼    ▼                 ▼
┌───────┐      ┌──────┐  ┌─────┐      ┌──────────┐
│  RDS  │      │Redis │  │ ECR │      │CloudWatch│
│PostgreSQL│   │Cache │  │Image│      │Logs/Alarm│
└───────┘      └──────┘  └─────┘      └──────────┘

── Local (Docker Compose) ──────────────────────────

Frontend React ──► API REST (FastAPI)
                      ├── PostgreSQL    ← source de vérité
                      ├── Redis         ← cache (retry + circuit breaker)
                      ├── Keycloak      ← auth OAuth2 / JWT
                      ├── OpenSearch    ← recherche full-text
                      ├── RabbitMQ      ← tâches asynchrones
                      ├── Kafka         ← bus d'événements
                      ├── S3Mock        ← stockage photos
                      ├── Prometheus    ← métriques
                      ├── Grafana       ← dashboards
                      └── OpenBao       ← secrets

── Pipeline Data ───────────────────────────────────

Airflow (DAG) → dlt (Extract-Load) → ClickHouse (OLAP)
                                    → dbt (Transform)
```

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
| 20 | **Cloud AWS** | ECS Fargate, ALB, CI/CD → ECR, CloudWatch, auto-scaling |

Détail de chaque phase : [`docs/phases/`](docs/phases/)

## Pipeline CI/CD

```
Git push ──► GitHub Actions
               │
               ├── Lint (ruff)
               ├── Audit sécurité (pip-audit)
               ├── Tests (pytest + PostgreSQL + Redis)
               │
               ├── Build → Push GHCR (image publique)
               └── Build → Push ECR → Deploy ECS Fargate (AWS)
```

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

### Infrastructure cloud (optionnel)

```bash
cd infra
terraform init
terraform apply    # Crée VPC, RDS, ElastiCache, ECS, ALB, CloudWatch
terraform destroy  # Supprime tout (ne pas oublier !)
```

## Documentation

- [`docs/progression.md`](docs/progression.md) — suivi des 20 phases
- [`docs/architecture-c4.md`](docs/architecture-c4.md) — diagrammes C4 (Mermaid)
- [`docs/phases/`](docs/phases/) — détail de chaque phase (objectifs, erreurs, apprentissages)

## Licence

Projet de formation — usage personnel et éducatif.
