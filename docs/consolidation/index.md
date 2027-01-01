# Notes de consolidation

Notes prises pendant la relecture du code, fichier par fichier. Le but : comprendre chaque ligne, pas juste "ce que ça fait globalement".

## Organisation

Les notes sont découpées par couche, en suivant la structure du projet :

| Fichier | Contenu | Fichiers couverts |
|---------|---------|-------------------|
| [notes-backend-api.md](notes-backend-api.md) | Couche API : connexion DB, config, schémas, orchestrateur, routes | database.py, config.py, schemas.py, main.py, restaurants.py, orders.py, images.py, search.py (router) |
| [notes-backend-services.md](notes-backend-services.md) | Couche services : cache, auth, messaging, events, search, storage, models, workers | cache.py, auth.py, messaging.py, events.py, search.py, storage.py, models.py, health.py, workers, scheduler.py, reindex.py, logging_config.py |
| [notes-pipeline.md](notes-pipeline.md) | Pipeline data : scripts ELT (dlt), modèles dbt, DAGs Airflow | elt_pipeline.py, elt_pipeline_dlt.py, elt_clickhouse.py, dbt (staging + marts), hello_dag.py, resto_elt_dag.py |
| [notes-infra.md](notes-infra.md) | Infrastructure : compose, Nginx, Dockerfile, CI/CD, Terraform complet | compose.yaml, reverse-proxy.conf, Dockerfile.prod, ci.yml, tous les .tf + modules |
| [notes-frontend.md](notes-frontend.md) | Frontend : React, TypeScript, Keycloak, pages | keycloak.ts, main.tsx, types.ts, api.ts, App.tsx, RestaurantList.tsx, RestaurantDetail.tsx, OrderList.tsx |
| [notes-tests.md](notes-tests.md) | Tests pytest, fixtures, migrations Alembic | conftest.py, test_*.py (7 fichiers), alembic env.py + 2 migrations |

## Vue d'ensemble de l'architecture

```
Navigateur
  |
  v
Nginx (TLS termination)
  +-- /api/*   -> FastAPI (backend)
  +-- /auth/*  -> Keycloak (auth)
  +-- /*       -> React (frontend)

FastAPI
  +-- PostgreSQL (source de verite)
  +-- Redis (cache, circuit breaker)
  +-- OpenSearch (recherche full-text)
  +-- S3/MinIO (images)
  +-- RabbitMQ (taches)
  +-- Kafka (evenements)

Pipeline data
  PostgreSQL -> dlt -> ClickHouse (raw) -> dbt -> ClickHouse (marts)
  Orchestre par Airflow

Infrastructure AWS
  ALB -> ECS Fargate -> RDS + ElastiCache
  Security Groups en cascade (moindre privilege)
  CI/CD : GitHub Actions (test -> build -> deploy)
```

## Concepts transversaux

- **Singleton** : engine (database.py), settings (config.py), _jwk_client (auth.py), producer Kafka, clients OpenSearch/S3
- **Depends()** : injection de dépendances FastAPI — pré-conditions avant chaque route
- **Dégradation gracieuse** : cache down → PostgreSQL direct, OpenSearch down → recherche indisponible
- **Idempotence** : queue_declare, ensure_index, upsert OpenSearch, upload S3, incremental dlt
- **Contrat d'interface** : schemas.py (Pydantic) ↔ types.ts (TypeScript) ↔ sources.yml (dbt)

## Règle Markdown

Ne jamais mettre `{...}` dans un titre `###` — VS Code interprète ça comme un attribut HTML et plante le preview. Utiliser `:id` au lieu de `{id}`.
