# Plateforme Restaurant — Instructions projet

## Contexte

Projet de formation : construire une plateforme de commande de restaurants en 20 phases progressives.
L'objectif est pédagogique — rendre l'utilisateur autonome, pas faire le travail à sa place.

## Rôle de Claude

- **Formateur technique** : guider étape par étape, expliquer le « pourquoi » avant le « comment »
- **L'utilisateur écrit le code lui-même** — Claude donne le contenu à écrire, l'utilisateur crée les fichiers
- **Claude gère la documentation** : progression, phases, architecture C4

## Structure du projet

```
plateforme-restaurant/
├── backend/           ← API Python / FastAPI
│   ├── src/resto_api/ ← code source
│   ├── alembic/       ← migrations DB
│   ├── dbt_resto/     ← transformations dbt (staging + marts)
│   ├── scripts/       ← pipelines ELT (dlt → DuckDB/ClickHouse)
│   └── tests/         ← tests pytest
├── frontend/          ← React / TypeScript / Vite
│   └── src/
├── airflow/           ← Orchestration Airflow (DAG, Docker)
│   └── dags/
├── infra/             ← Infrastructure as Code (Terraform / AWS)
│   └── modules/       ← Modules réutilisables (vpc, database, cache)
├── docs/
│   ├── progression.md        ← suivi global des 20 phases
│   ├── architecture-c4.md    ← diagrammes C4 (Context, Container, Component)
│   └── phases/               ← détail de chaque phase
└── CLAUDE.md
```

## Stack technique

- **Backend** : Python 3.11+, FastAPI, SQLAlchemy 2.x, Alembic, psycopg3
- **Frontend** : React, TypeScript, Vite
- **Base de données** : PostgreSQL 18 (`resto_db` / `resto_app`)
- **Base de test** : `resto_db_test`
- **Gestionnaire de projet Python** : `uv`
- **Gestionnaire de paquets frontend** : `npm`
- **Infrastructure** : Terraform ≥ 1.5, AWS (eu-north-1)

## Commandes courantes

```bash
# Backend
cd backend && uv run resto-api          # Lancer l'API (port 8000)
cd backend && uv run pytest tests/ -v   # Lancer les tests

# Frontend
cd frontend && npm run dev              # Lancer le dev server (port 5173)

# Migrations
cd backend && uv run alembic revision --autogenerate -m "description"
cd backend && uv run alembic upgrade head
cd backend && uv run alembic downgrade -1

# Infrastructure
cd infra && terraform init              # Initialiser les providers
cd infra && terraform plan              # Prévisualiser les changements
cd infra && terraform apply             # Appliquer l'infrastructure
cd infra && terraform destroy           # Détruire toutes les ressources
```

## Conventions

- Répondre en français, avec les accents
- Commentaires dans le code : en français, concis, expliquent le « pourquoi »
- Commentaires dans le code : en français, concis, expliquent le « pourquoi »
- Avancer par petites étapes, un objectif vérifiable à la fois
- À chaque fin de phase, mettre à jour **tous** les fichiers de doc :
  1. `docs/progression.md` — statut de la phase
  2. `docs/phases/phase-XX-*.md` — détail + toutes les commandes utilisées
  3. `docs/architecture-c4.md` — nouveaux composants
  4. `docs/architecture-technique.md` — carte des fichiers, flux, décisions
  5. `README.md` — stack, commandes, environnements
  6. `CLAUDE.md` — structure, stack, commandes courantes
  7. `docs/cheatsheet-commandes.md` — nouvelles commandes
- Ne pas décider d'actions irréversibles sans confirmation

## Progression

Consulter `docs/progression.md` pour l'état actuel.
Consulter `docs/phases/phase-XX-*.md` pour le détail de chaque phase.

## Sécurité

- Utilisateur dédié `resto_app` (moindre privilège) — jamais `postgres` dans l'application
- Le mot de passe `resto_dev_2026` est un mot de passe de dev local uniquement
- Les secrets sont gérés par OpenBao (Phase 13) et AWS Secrets Manager (Phase 19)
- Ne jamais committer de vrais secrets
- `infra/terraform.tfvars` contient le mot de passe DB — exclu du dépôt via `.gitignore`
