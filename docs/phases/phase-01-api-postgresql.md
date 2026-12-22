# Phase 1 — API FastAPI + PostgreSQL

**Objectif** : Une API fonctionnelle permettant de créer, consulter, modifier et supprimer des commandes.

**Pourquoi c'est la première étape** : L'API et la base de données sont le cœur contractuel de la plateforme. Tous les autres composants (frontend, messaging, cache, recherche) s'y branchent. Solidifier le pivot d'abord, brancher ensuite.

---

## Étapes

### 1.1 — Installer PostgreSQL

**Problème résolu** : On a besoin d'une source de vérité pour les données métier. PostgreSQL fournit des transactions ACID, des contraintes d'intégrité (contrat d'interface côté données) et une réplication native pour plus tard.

**Choix** : PostgreSQL 18 (dernière version stable, sortie septembre 2025, support jusqu'en 2030) installé directement sur Windows. Pas de VM à ce stade — on évitera la complexité réseau prématurée, on isolera en Phase 10 avec Docker.

**Pourquoi la 18** : projet neuf, aucune contrainte de compatibilité. La 18 apporte l'I/O asynchrone, UUIDv7 natif, et des améliorations de réplication logique (utile en Phase 15).

**Installation** :

1. Télécharger PostgreSQL 18 depuis https://www.enterprisedb.com/downloads/postgres-postgresql-downloads
2. Installer avec les options par défaut :
   - Répertoire : `C:\Program Files\PostgreSQL\18`
   - Composants : tous (Server, pgAdmin, Command Line Tools)
   - Port : 5432
   - Mot de passe superadmin (`postgres`) : à noter
3. Ajouter `C:\Program Files\PostgreSQL\18\bin` au PATH Windows
4. Vérifier : `psql --version` dans un nouveau terminal

**Création de la base projet** :

```sql
-- Se connecter : psql -U postgres
CREATE USER resto_app WITH PASSWORD 'resto_dev_2026';
CREATE DATABASE resto_db OWNER resto_app;
\q
```

**Convention de nommage** : `resto_app` = compte de service de l'application restaurant (suffixe `_app` pour distinguer des comptes humains). `resto_db` = base de données du domaine restauration. Pour les tests plus tard : `resto_db_test`.

**Principe appliqué** — moindre privilège : l'application se connecte avec un utilisateur dédié (`resto_app`), pas avec le superadmin. Si l'app est compromise, l'attaquant n'accède qu'à `resto_db`.

**Vérifications** :

```bash
# Connexion avec l'utilisateur projet
psql -U resto_app -d resto_db

# Dans psql :
SELECT current_user, current_database();
-- Attendu : resto_app | resto_db

\dt
-- Attendu : Did not find any relations.
```

**Test de sécurité (doit échouer)** :

```sql
-- Connecté en tant que resto_app sur la base postgres :
DROP DATABASE postgres;
-- Attendu : ERROR: must be owner of database postgres
```

**Statut** : ✅ Fait

**Note** : sous Git Bash, utiliser `psql -W` pour forcer le prompt de mot de passe (sinon il reste muet).

---

### 1.2 — Initialiser le projet Python avec uv

**Problème résolu** : On a besoin d'un environnement Python isolé et reproductible pour le backend. `uv` gère le projet (dépendances, venv, lockfile) en un seul outil — comme un `pom.xml` + `mvn` pour Java.

**Ce qui a été fait** :

1. `uv init --name resto-api --no-readme` dans `backend/` → crée `pyproject.toml`, `.python-version`
2. Suppression du `.git/` imbriqué (le dépôt Git sera à la racine)
3. `uv add fastapi "uvicorn[standard]" sqlalchemy "psycopg[binary]" alembic` → installe les dépendances Phase 1

**Fichiers clés** :
- `pyproject.toml` : contrat d'interface du projet (dépendances, version Python, métadonnées)
- `uv.lock` : versions exactes figées (reproductibilité — même build sur toutes les machines)
- `.venv/` : environnement virtuel isolé (pas de pollution entre projets)

**Dépendances installées** :

| Paquet | Rôle |
|---|---|
| `fastapi` | Framework API REST |
| `uvicorn[standard]` | Serveur ASGI (hot-reload en dev) |
| `sqlalchemy` | ORM — pont entre Python et PostgreSQL |
| `psycopg[binary]` | Driver PostgreSQL |
| `alembic` | Migrations versionnées du schéma DB |

**Vérification** :

```bash
uv run python -c "import fastapi; print(fastapi.__version__)"
# Attendu : 0.163.1
```

**Statut** : ✅ Fait

---

### 1.3 — Première route FastAPI (health check)

**Problème résolu** : Avant d'ajouter des modèles ou du CRUD, on valide que le framework est bien câblé — c'est le « ping-pong » d'intégration : si le health check ne répond pas, inutile d'aller plus loin.

**Ce qui a été fait** :

1. Création de `src/resto_api/main.py` avec l'app FastAPI et une route `GET /health`
2. Modification de `src/resto_api/__init__.py` pour que `uv run resto-api` lance Uvicorn avec hot-reload

**Fichiers** :
- `src/resto_api/main.py` : l'application FastAPI (point d'entrée ASGI `resto_api.main:app`)
- `src/resto_api/__init__.py` : fonction `main()` pour le script entry point (`uv run resto-api`)

**Vérifications** :

```bash
# Lancer le serveur
cd backend && uv run resto-api

# Dans un autre terminal
curl http://127.0.0.1:8000/health
# Attendu : {"status":"ok"}

# Swagger UI automatique
# Ouvrir http://127.0.0.1:8000/docs dans le navigateur
```

**Statut** : ✅ Fait

---

### 1.4 — Connexion à PostgreSQL

**Problème résolu** : L'API doit pouvoir parler à la base de données. On câble le connecteur (SQLAlchemy + psycopg3) et on externalise la configuration.

**Ce qui a été fait** :

1. Création de `src/resto_api/config.py` — URL de connexion externalisée dans un objet `Settings`
2. Création de `src/resto_api/database.py` — engine (pool de connexions), session factory, classe Base

**Concepts clés** :
- Engine = pool de connexions (pas de reconnexion à chaque requête)
- Session = unité de travail (accumule les opérations, commit/rollback atomique)
- `get_db()` = injection de session avec fermeture garantie (pattern open/close)
- `Base` = registre des modèles SQLAlchemy (utilisé par Alembic pour les migrations)

**Vérification** :

```bash
uv run python -c "
from resto_api.database import engine
from sqlalchemy import text
with engine.connect() as conn:
    result = conn.execute(text('SELECT current_user, current_database()'))
    print(result.fetchone())
"
# Résultat : ('resto_app', 'resto_db')
```

**Statut** : ✅ Fait

---

### 1.5 — Modèles de données et migrations Alembic

**Problème résolu** : On a besoin de tables dans la base, mais on ne les crée jamais à la main. Alembic versionne les changements de schéma — comme un changelog de contrat côté données. Rejouable, réversible, traçable.

**Ce qui a été fait** :

1. Création de `src/resto_api/models.py` — 3 modèles SQLAlchemy :
   - `Restaurant` (id, name, address, created_at)
   - `MenuItem` (id, restaurant_id → FK, name, price, created_at)
   - `Order` (id, restaurant_id → FK, customer_name, status → Enum, total, created_at)
   - `OrderStatus` — enum Python : pending → confirmed → preparing → ready → delivered / cancelled
2. `uv run alembic init alembic` — initialisation d'Alembic
3. Configuration : URL dans `alembic.ini`, `Base.metadata` dans `alembic/env.py`
4. `uv run alembic revision --autogenerate -m "create restaurants, menu_items, orders"` — génération auto
5. `uv run alembic upgrade head` — application de la migration

**Concepts clés** :
- `models.py` = contrat avec la base (format interne). `schemas.py` = contrat avec les clients (format d'échange)
- Clés étrangères = contrat entre tables (intégrité référentielle garantie par PostgreSQL)
- `alembic_version` = curseur de rejeu (Alembic sait quelle migration a été appliquée)
- `--autogenerate` = Alembic compare les modèles Python vs l'état réel de la base

**Vérification** :

```bash
psql -U resto_app -d resto_db -c "\dt"
# Résultat : 4 tables — restaurants, menu_items, orders, alembic_version
```

**Statut** : ✅ Fait

---

### 1.6 — Schémas Pydantic et routes CRUD

**Problème résolu** : Exposer les données via une API REST avec un contrat d'échange (Pydantic) découplé du contrat base (SQLAlchemy).

**Ce qui a été fait** :

1. Création de `src/resto_api/schemas.py` — schémas Pydantic (Create / Read / UpdateStatus)
2. Enrichissement de `src/resto_api/main.py` — routes CRUD complètes

**Endpoints** :

| Verbe | Route | Action |
|---|---|---|
| POST | `/restaurants` | Créer un restaurant |
| GET | `/restaurants` | Lister les restaurants |
| GET | `/restaurants/{id}` | Consulter un restaurant |
| POST | `/restaurants/{id}/menu-items` | Ajouter un article au menu |
| GET | `/restaurants/{id}/menu-items` | Lister le menu |
| POST | `/orders` | Créer une commande |
| GET | `/orders` | Lister les commandes |
| GET | `/orders/{id}` | Consulter une commande |
| PATCH | `/orders/{id}` | Changer le statut |

**Concepts clés** :
- Schémas Create (entrée) vs Read (sortie) = découplage format interne / format d'échange
- `Depends(get_db)` = injection de dépendances (session auto-gérée)
- 422 automatique par Pydantic = contrôle de format à l'entrée
- 404 manuel avec `HTTPException` = validation métier

**Vérification** :

```bash
# Flux complet testé : POST restaurant → POST menu-item → POST order → GET order → PATCH status
# 422 testé : statut invalide rejeté avec détail de l'erreur
```

**Statut** : ✅ Fait

---

### 1.7 — Tests avec pytest

**Problème résolu** : Les tests manuels avec curl ne se rejouent pas automatiquement. pytest permet le rejeu de non-régression — si on modifie le code demain, on saura immédiatement si quelque chose est cassé.

**Ce qui a été fait** :

1. Création de `resto_db_test` — base PostgreSQL dédiée aux tests (isolation)
2. `uv add --dev pytest httpx` — dépendances de test
3. Création de `tests/conftest.py` — fixtures : base vierge avant chaque test + client HTTP de test
4. Création de `tests/test_orders.py` — 9 tests d'intégration couvrant le flux complet

**Tests** :
- Création, listing, consultation de restaurants
- Ajout d'articles au menu (+ 404 si restaurant inexistant)
- Création de commandes (+ 404 si restaurant inexistant)
- Modification de statut (+ 422 si statut invalide)

**Concepts clés** :
- Fixtures pytest = setup/teardown automatique (tables recréées avant chaque test)
- `dependency_overrides` = substitution de dépendance (on branche la base de test au lieu de la base de dev)
- Pattern Arrange / Act / Assert
- Tests d'intégration avec une vraie base PostgreSQL, pas de mocks

**Vérification** :

```bash
uv run pytest tests/ -v
# Résultat : 9 passed
```

**Statut** : ✅ Fait

---

### 1.8 — Gestion des erreurs et logs

**Problème résolu** : Sans logs, quand ça casse en production, tu es aveugle. Sans gestionnaire d'erreurs global, une exception inattendue renvoie du HTML brut au client.

**Ce qui a été fait** :

1. Ajout du logger `resto_api` avec format horodaté dans `main.py`
2. Ajout d'un `exception_handler(Exception)` global → log + réponse JSON 500 propre
3. Logs sur les actions métier : création restaurant, ajout article, création commande, changement de statut

**Concepts clés** :
- Logger nommé par module (pas `print()`) — en phase 14 on branchera OpenTelemetry dessus
- Gestionnaire d'erreurs global = dead letter en intégration (capture, trace, réponse)
- Logs des transitions de statut → traçabilité du cycle de vie de la commande

**Vérification** :

```bash
# Les logs apparaissent dans la console du serveur à chaque action
# Les 9 tests passent toujours
uv run pytest tests/ -v
```

**Statut** : ✅ Fait

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/src/resto_api/__init__.py` | Point d'entrée Uvicorn — lance le serveur via `uv run resto-api` |
| `backend/src/resto_api/config.py` | Configuration centralisée (BaseSettings) — URL base de données |
| `backend/src/resto_api/database.py` | Connexion PostgreSQL — engine, session factory, `get_db()` |
| `backend/src/resto_api/models.py` | Modèles SQLAlchemy — tables Restaurant, MenuItem, Order |
| `backend/src/resto_api/schemas.py` | Schémas Pydantic — contrats d'échange API (Create / Read) |
| `backend/src/resto_api/main.py` | Setup app + middlewares + include_router (refactorisé post-projet) |
| `backend/src/resto_api/routers/health.py` | Route `/health` — health check des dépendances |
| `backend/src/resto_api/routers/restaurants.py` | CRUD restaurants + menu items |
| `backend/src/resto_api/routers/orders.py` | CRUD commandes + publication RabbitMQ/Kafka |
| `backend/src/resto_api/routers/images.py` | Upload photo + proxy S3 |
| `backend/src/resto_api/routers/search.py` | Recherche full-text OpenSearch |
| `backend/alembic/` | Migrations versionnées du schéma DB |
| `backend/tests/conftest.py` | Fixtures pytest — base de test, client HTTP, isolation |
| `backend/tests/test_orders.py` | 9 tests d'intégration (CRUD complet + erreurs) |

## Concepts clés appris

- [x] Transactions ACID
- [x] Principe du moindre privilège (utilisateur dédié)
- [x] Contrat d'interface : schémas Pydantic (entrée/sortie API) vs modèles SQLAlchemy (contrat avec la base)
- [x] Migrations versionnées (Alembic) — pourquoi ne jamais modifier le schéma à la main en production
- [x] Tests d'intégration avec une vraie base de données
- [x] Injection de dépendances (Depends + dependency_overrides)
- [x] Logs structurés et gestionnaire d'erreurs global

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
