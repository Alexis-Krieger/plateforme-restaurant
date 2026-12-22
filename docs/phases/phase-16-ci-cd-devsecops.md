# Phase 16 — CI/CD et DevSecOps

## Pourquoi cette phase ?

Un projet qui tourne uniquement en local, sans automatisation de validation, est un risque. La CI/CD automatise les contrôles : chaque push est vérifié (tests, qualité, sécurité) et un livrable prêt à déployer est publié automatiquement.

### Analogie intégration

Le pipeline CI/CD est un **connecteur de validation** dans un flux : avant que le message (le code) passe au système cible (la production), il est contrôlé (tests OK ? code propre ? dépendances sûres ? image construite ?). Si le contrôle échoue, le message est rejeté avant d'impacter le système.

## Étapes

### 16.1 — Git init + GitHub

**Objectif** : Versionner le projet et le publier sur GitHub.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- `git init` + premier commit (tout le projet, phases 1-15)
- Dépôt public sur GitHub (SSH)
- Vérification des `.gitignore` (racine + backend + frontend)
- Revue des fichiers sensibles avant commit : mots de passe dev acceptés (formation uniquement)

---

### 16.2 — Pipeline CI : Tests automatiques

**Objectif** : Exécuter `pytest` automatiquement à chaque push.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- `.github/workflows/ci.yml` avec GitHub Actions
- Services PostgreSQL 18 et Redis 7.4 dans le runner CI
- `astral-sh/setup-uv@v4` pour installer uv
- Tests exécutés avec `uv run pytest tests/ -v`
- Tests S3 skippés en CI (`@pytest.mark.skipif(CI == "true")`)

**Problèmes rencontrés et corrigés** :
- `ensure_index()` plantait au démarrage sans OpenSearch → try/except (graceful degradation)
- `index_restaurant()` dans les endpoints → try/except sur les 3 appels
- `publish_message()` (RabbitMQ) bloquait indéfiniment → timeout + try/except
- `producer.flush()` (Kafka) bloquait indéfiniment → `flush(timeout=5)` + try/except
- `pika.BlockingConnection` sans timeout → `connection_attempts=1, socket_timeout=5`

**Apprentissage clé** : La CI a forcé à rendre l'API résiliente à l'absence de dépendances optionnelles — un vrai gain de robustesse, pas juste un fix pour la CI.

---

### 16.3 — Pipeline CI : Lint & sécurité

**Objectif** : Vérifier la qualité du code et les vulnérabilités des dépendances.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- `ruff` ajouté (linting Python) : auto-fix imports (`--fix`), config dans `pyproject.toml`
- `pip-audit` ajouté (scan de vulnérabilités CVE dans les dépendances)
- Règles ruff ignorées : `B008` (Depends FastAPI = faux positif), `BLE001` (except Exception = dégradation gracieuse), `DTZ003` (utcnow déprécié)

**Vulnérabilité détectée et corrigée** :
- `python-jose` + `ecdsa` : 3 CVE connues, pas de version corrigée
- Migration vers `PyJWT[crypto]` : librairie maintenue, zéro CVE
- Le pipeline a détecté un vrai problème de sécurité **avant** la production

---

### 16.4 — Pipeline CI : Build Docker

**Objectif** : Vérifier que l'image Docker se construit à chaque push.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- Job `build` avec `needs: test` (build seulement si les tests passent)
- `docker build -t resto-api:ci backend/`

---

### 16.5 — Pipeline CD : Push image sur GHCR

**Objectif** : Publier l'image Docker sur GitHub Container Registry.

**Statut** : ✅ Fait

**Ce qui a été fait** :
- `docker/login-action@v3` pour l'authentification GHCR
- Double tag : SHA court (traçabilité) + `latest` (commodité)
- `permissions: packages: write` sur le job
- Repository Settings → Workflow permissions → Read and write

**Erreurs rencontrées** :
- Tag avec majuscules refusé → `tr '[:upper:]' '[:lower:]'` pour forcer le lowercase
- `${GITHUB_SHA::7}` non interprété → `$(echo $GITHUB_SHA | cut -c1-7)`
- `denied` au push → permissions du GITHUB_TOKEN en lecture seule par défaut

---

### 16.6 — Bilan DevSecOps

**Pipeline final** :

```
Push → Lint (ruff) → Audit (pip-audit) → Tests (pytest) → Build Docker → Push GHCR
```

**Ce qui est automatisé** :
| Contrôle | Outil | Quand |
|----------|-------|-------|
| Qualité du code | ruff | Chaque push |
| Vulnérabilités dépendances | pip-audit | Chaque push |
| Tests fonctionnels | pytest + PostgreSQL + Redis | Chaque push |
| Construction image | docker build | Après les tests |
| Publication image | GHCR | Après le build |

**Ce qui manquerait en production** :
| Besoin | Outil / solution |
|--------|-----------------|
| Tests frontend | Jest / Vitest dans un job séparé |
| Tests d'intégration complets | Docker Compose dans la CI (tous les services) |
| Scan d'image Docker | Trivy, Grype |
| Analyse statique sécurité (SAST) | Bandit, Semgrep |
| Scan de secrets | Gitleaks, TruffleHog |
| CD vers un cluster | ArgoCD, Flux, ou GitHub Actions deploy |
| Environnement de staging | Déploiement auto vers un env de test |
| Tests de charge | Locust, k6 |
| Revue de code obligatoire | Branch protection rules + PR reviews |

---

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `.github/workflows/ci.yml` | Pipeline GitHub Actions — lint, audit, tests, build Docker, push GHCR |
| `backend/src/resto_api/auth.py` | Migration python-jose → PyJWT (correction CVE) |
| `backend/src/resto_api/main.py` | try/except sur OpenSearch, RabbitMQ, Kafka (dégradation gracieuse pour la CI) |
| `backend/src/resto_api/events.py` | `flush(timeout=5)` — évite le blocage infini en CI |
| `backend/src/resto_api/messaging.py` | `connection_attempts=1, socket_timeout=5` — timeout RabbitMQ |
| `backend/tests/test_storage.py` | `@pytest.mark.skipif(CI)` sur les tests S3 |
| `backend/pyproject.toml` | Config ruff : règles ignorées (B008, BLE001, DTZ003) |

## Erreurs rencontrées (toute la phase)

| Problème | Cause | Solution |
|----------|-------|---------|
| OpenSearch plante au démarrage en CI | `ensure_index()` sans protection | try/except avec warning |
| OpenSearch plante dans les endpoints | `index_restaurant()` sans protection | try/except avec warning |
| RabbitMQ bloque indéfiniment | `BlockingConnection` sans timeout | `connection_attempts=1, socket_timeout=5` |
| Kafka bloque indéfiniment | `producer.flush()` sans timeout | `flush(timeout=5)` |
| CVE dans python-jose | Librairie non maintenue | Migration vers PyJWT |
| Tag Docker en majuscules | GitHub username avec majuscule | `tr '[:upper:]' '[:lower:]'` |
| `${GITHUB_SHA::7}` vide | Syntaxe bash interprétée par Actions | `$(echo $GITHUB_SHA \| cut -c1-7)` |
| Push GHCR refusé | GITHUB_TOKEN en lecture seule | Workflow permissions → Read and write |

## Ce que j'ai appris

- **CI** : GitHub Actions = workflows YAML, jobs, steps, services (PostgreSQL/Redis dans le runner)
- **CD** : Build + push image Docker vers GHCR automatiquement
- **DevSecOps** : la sécurité dans le pipeline (`pip-audit`) détecte de vraies CVE
- **Résilience** : la CI force à rendre l'app robuste à l'absence de dépendances optionnelles
- Le pipeline est un **filet de sécurité** : chaque push est contrôlé avant d'être considéré valide
- `ruff` : linter Python rapide, auto-fix imports, configurable dans `pyproject.toml`
- `pip-audit` : scanne les dépendances contre la base de données CVE
- GHCR : registre d'images gratuit pour les dépôts publics, intégré à GitHub
