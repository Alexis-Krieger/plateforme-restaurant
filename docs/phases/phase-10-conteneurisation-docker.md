# Phase 10 — Conteneurisation (Docker)

**Objectif** : Conteneuriser toute la plateforme — l'API, le worker, le scheduler et le frontend — pour que chaque composant tourne dans son propre conteneur Docker, avec un `docker compose` qui lance tout en une commande.

**Pourquoi maintenant** : Jusqu'ici, chaque service est lancé manuellement dans un terminal séparé (API, worker, scheduler, frontend). Les dépendances (PostgreSQL, Redis, RabbitMQ, Kafka, etc.) sont aussi lancées à la main avec `docker run`. C'est ingérable en équipe et en production. Docker résout ça : chaque composant est packagé avec ses dépendances, et `docker compose` orchestre le tout.

**Analogie intégration** : Un conteneur est un **package de déploiement standardisé**. Comme un colis normalisé : peu importe ce qu'il y a dedans, le transporteur (Docker) sait le manipuler. L'image Docker est le contrat de déploiement — elle décrit exactement ce qu'il faut pour faire tourner le service.

---

## Concepts clés

### Image Docker — Le plan de construction

Une **image** est un snapshot immuable qui contient le code, les dépendances et la configuration d'un service. On la construit avec un `Dockerfile`.

### Conteneur — L'instance qui tourne

Un **conteneur** est une instance d'une image. Comme la différence entre une classe (image) et un objet (conteneur) en programmation.

### Dockerfile — La recette

Le `Dockerfile` décrit comment construire l'image, étape par étape : OS de base, installation des dépendances, copie du code, commande de démarrage.

### Docker Compose — L'orchestre local

`docker compose` définit et lance plusieurs conteneurs ensemble. Un fichier `compose.yaml` décrit tous les services, leurs ports, volumes et dépendances.

### Multi-stage build — Optimisation

Technique pour réduire la taille de l'image : un stage de build (avec les outils de compilation) et un stage final (avec juste le nécessaire pour tourner).

---

## Étapes

### 10.1 — Dockerfile du backend (API)

**Problème résolu** : L'API FastAPI doit être packagée dans une image Docker pour être déployée de manière standardisée.

**Ce qui a été fait** :

1. Création de `backend/Dockerfile` — image basée sur `python:3.11-slim` :
   - `COPY --from=ghcr.io/astral-sh/uv:latest` → installe uv depuis son image officielle (multi-stage copy)
   - `uv sync --frozen --no-dev --no-install-project` → installe les dépendances sans le projet (layer caching)
   - Copie du code source (`src/`, `alembic/`, `alembic.ini`)
   - `uv sync --frozen --no-dev` → installe le projet lui-même (maintenant que le code est là)
   - `--host 0.0.0.0` → écoute sur toutes les interfaces (obligatoire dans un conteneur)
2. Création de `backend/.dockerignore` — exclut `.venv` et `__pycache__`
3. Build : `docker build -t resto-api .` → image de **121 MB**

**Erreur rencontrée** : un seul `uv sync` échouait avec `Expected a Python module at: src/resto_api/__init__.py` — le code source n'était pas encore copié. Résolu en séparant en deux étapes : `--no-install-project` d'abord (dépendances), puis `uv sync` après la copie du code.

**Concepts clés** :
- Layer caching : copier `pyproject.toml` avant le code source → Docker ne réinstalle les dépendances que quand elles changent
- `--no-install-project` : séparer l'installation des dépendances de celle du projet
- `.dockerignore` : comme `.gitignore` mais pour Docker — réduit le contexte de build

**Statut** : ✅ Fait

---

### 10.2 — Dockerfile du frontend

**Problème résolu** : Le frontend React doit être compilé et servi par un serveur web léger en production.

**Ce qui a été fait** :

1. Création de `frontend/Dockerfile` — **multi-stage build** :
   - Stage 1 (`node:20-alpine AS build`) : `npm ci` + `npm run build` → produit `dist/`
   - Stage 2 (`nginx:alpine`) : copie uniquement `dist/` depuis le stage build
   - Résultat : l'image finale ne contient ni Node.js ni `node_modules`
2. Création de `frontend/.dockerignore` — exclut `node_modules` et `dist`
   - Impact : contexte de build passé de **106 MB à 1.5 KB**
3. Build : `docker build -t resto-frontend .` → image de **29 MB**

**Erreur rencontrée** : Nginx renvoyait 404 sur les routes React Router (`/orders`). Résolu en ajoutant `frontend/nginx.conf` avec `try_files $uri $uri/ /index.html` — Nginx renvoie `index.html` pour toutes les routes, React Router prend le relais côté navigateur.

**Concepts clés** :
- Multi-stage build : un stage de compilation (lourd) et un stage d'exécution (léger)
- `npm ci` : installation déterministe (respecte exactement le `package-lock.json`)
- `npm run build` → Vite compile TypeScript/React en fichiers statiques optimisés
- Nginx sert les fichiers statiques — pas besoin de Node.js en production
- `.dockerignore` : évite de transférer `node_modules` (106 MB) inutilement
- `try_files` + SPA : Nginx doit renvoyer `index.html` pour toutes les routes (React Router gère côté client)

**Statut** : ✅ Fait

---

### 10.3 — Docker Compose (tous les services)

**Problème résolu** : Lancer 12 services à la main est ingérable. Un seul `docker compose up` doit tout orchestrer.

**Ce qui a été fait** :

1. Création de `compose.yaml` à la racine — 12 services :
   - Infrastructure : postgres, redis, rabbitmq, kafka, opensearch, mailhog, s3mock, keycloak
   - Application : api, worker, scheduler, frontend
2. `pydantic-settings` (`BaseSettings`) remplace `BaseModel` dans `config.py` → lit les variables d'environnement automatiquement
3. `alembic/env.py` modifié pour lire `DATABASE_URL` depuis l'environnement
4. Fichier `keycloak/resto-realm.json` — import automatique du realm au démarrage (infrastructure as code)
5. CORS : ajout de `http://localhost` (port 80) en plus de `http://localhost:5173`

**Erreurs rencontrées et corrigées** :

| Problème | Cause | Solution |
|---|---|---|
| PostgreSQL crash | Volume PG 18 incompatible (nouveau format) | Mount sur `/var/lib/postgresql` + suppression ancien volume |
| API/Worker crashent au démarrage | Dépendances pas encore prêtes (`service_started` ≠ service prêt) | `restart: on-failure` |
| Alembic → localhost au lieu de postgres | URL en dur dans `alembic.ini` | `env.py` lit `DATABASE_URL` si définie |
| `BaseModel` ignore les env vars | Pydantic BaseModel ne lit pas l'environnement | `pydantic-settings` + `BaseSettings` |
| Keycloak vierge | Conteneur neuf, pas de realm | Fichier d'import JSON + `--import-realm` |
| "Failed to fetch" dans le frontend | CORS n'autorisait que `localhost:5173` | Ajout de `http://localhost` aux origines |
| Alembic 404 sur Keycloak | `KEYCLOAK_URL` sans `/realms/resto` | URL complète dans le compose |
| Nginx 404 sur `/orders` | Nginx cherche un fichier `/orders` au lieu de laisser React Router gérer | `try_files $uri $uri/ /index.html` dans `nginx.conf` |
| S3Mock `initialBuckets` ignoré | Bug dans la version `latest` | Version fixée à `4.3.0` |
| Images S3Mock non persistées au redémarrage | S3Mock ne recharge pas l'index depuis le disque | Limitation acceptée — données de test recréées à chaque redémarrage |

**Concepts clés** :
- Noms de service = noms réseau Docker (`postgres:5432` au lieu de `localhost:5432`)
- `depends_on` + `condition: service_healthy` pour l'ordre de démarrage
- `restart: on-failure` : résilience au démarrage (retry automatique)
- Volume nommé `pgdata` : données PostgreSQL persistent entre redémarrages
- Configuration par l'environnement (12-factor app) : même code, config différente selon l'environnement
- Même image Docker pour api/worker/scheduler, seul le `command` change

**Lancement** :

```bash
docker compose up --build
# ou en arrière-plan :
docker compose up --build -d
```

**Statut** : ✅ Fait

---

### 10.4 — Vérification de bout en bout

**Problème résolu** : Vérifier que tous les services communiquent correctement via Docker Compose.

**Ce qui a été fait** :

1. `docker compose ps` → 12 services Up
2. Migration Alembic dans le conteneur : `MSYS_NO_PATHCONV=1 docker compose exec api uv run alembic upgrade head`
3. Création d'un restaurant + menu item via curl avec token Keycloak (testrestaurateur)
4. Frontend (`http://localhost`) : login Keycloak → affichage du restaurant → navigation React Router OK
5. Upload d'image via curl → S3Mock fonctionnel depuis le conteneur API

**Bonnes pratiques apprises** :
- Toujours fixer les versions des images (pas de `latest` en compose)
- `MSYS_NO_PATHCONV=1` nécessaire pour `docker compose exec` sous Git Bash / Windows
- Les données de test (images S3) doivent être recréées après un `docker compose down -v`

**Statut** : ✅ Fait

---

### 10.5 — Tests en environnement conteneurisé

**Objectif** : Lancer les tests dans un conteneur Docker.

**Statut** : ⏭️ Reporté — les tests dépendent de nombreux services externes (PostgreSQL, OpenSearch, Kafka, Keycloak). La complexité de configuration est disproportionnée par rapport au gain. Les tests continuent de tourner en local (`uv run pytest`).

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/Dockerfile` | Image Docker de l'API — python:3.11-slim + uv + code source |
| `backend/.dockerignore` | Exclut .venv et __pycache__ du contexte de build |
| `frontend/Dockerfile` | Multi-stage build — Node (build) → Nginx (serve) |
| `frontend/.dockerignore` | Exclut node_modules et dist |
| `frontend/nginx.conf` | Config Nginx — `try_files` pour le SPA React Router |
| `compose.yaml` | Orchestre les 12 services (infra + app) en une commande |
| `keycloak/resto-realm.json` | Import automatique du realm Keycloak (infrastructure as code) |
| `backend/src/resto_api/config.py` | Migration BaseModel → BaseSettings (lit les env vars) |
| `backend/alembic/env.py` | Lecture de DATABASE_URL depuis l'environnement |

## Concepts clés à apprendre

- [x] Dockerfile (FROM, COPY, RUN, CMD, EXPOSE)
- [x] Image vs Conteneur
- [x] Docker Compose (services, ports, volumes, depends_on)
- [x] Multi-stage build (réduction taille image)
- [x] Réseau Docker (communication entre conteneurs)
- [x] Variables d'environnement (configuration par l'environnement)

## Notes personnelles

<!-- Ajoute tes observations, difficultés rencontrées, choses à revoir -->
