# Phase 17 — Data Engineering (ELT avec dlt + dbt + DuckDB + Airflow)

## Pourquoi cette phase ?

Les données de commandes dans PostgreSQL servent à l'opérationnel (passer une commande, consulter un menu). Mais pour répondre à des questions métier (quel restaurant vend le plus ? quel est le panier moyen ? quelle est la tendance hebdo ?), il faut extraire ces données, les transformer et les stocker dans un format optimisé pour l'analyse.

### Analogie intégration

C'est un flux ELT classique : extraction depuis une source (PostgreSQL), chargement dans une cible analytique (DuckDB), puis transformation déclarative (dbt = mapping SQL versionné). L'orchestration par Airflow est l'équivalent d'un ordonnanceur de flux (Control-M, cron avancé) qui planifie, enchaîne et surveille les étapes.

## Stack

| Outil | Rôle | Installation |
|---|---|---|
| **dlt** | Extract-Load (EL) — extraction incrémentale depuis PostgreSQL | `pip install dlt[duckdb]` |
| **DuckDB** | Data warehouse local (OLAP) — stockage colonne | Inclus avec dlt |
| **dbt-duckdb** | Transform (T) + tests de données | `pip install dbt-duckdb` |
| **Airflow** | Orchestration — planification, retries, monitoring | Docker Compose |

## Flux global

```
PostgreSQL (OLTP) ──dlt──▶ DuckDB (raw) ──dbt──▶ DuckDB (marts) ──▶ Grafana
   source              Extract-Load          Transform            Visualisation
                                 │
                        Airflow orchestre tout
```

## Étapes

### Partie 1 — Pipeline ELT (sans Docker)

### 17.1 — Setup DuckDB

**Objectif** : Installer DuckDB et vérifier qu'il fonctionne.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Installer `duckdb` via uv
- Créer `analytics.duckdb`, créer une table de test, requêter
- Comprendre la différence entre stockage ligne (PostgreSQL) et stockage colonne (DuckDB)

---

### 17.2 — Extract-Load avec dlt

**Objectif** : Extraire les données de PostgreSQL et les charger brutes dans DuckDB.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Installer `dlt[duckdb]`
- Écrire un pipeline Python qui lit `orders`, `restaurants`, `menu_items` depuis PostgreSQL
- Charger les données brutes dans le schéma `raw` de DuckDB
- Vérifier que les données sont bien là avec des requêtes SQL

**Concept clé** : séparation OLTP (PostgreSQL = opérationnel) / OLAP (DuckDB = analytique). On ne lance pas de requêtes d'analyse sur la base de prod.

---

### 17.3 — Chargement incrémental

**Objectif** : Ne recharger que les nouvelles lignes à chaque exécution.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Configurer dlt pour utiliser `updated_at` comme curseur incrémental
- Exécuter le pipeline 2 fois : la 2ème ne doit charger que le delta
- Vérifier l'état sauvegardé par dlt (où il s'est arrêté)

**Analogie intégration** : c'est un flux delta — comme un poll sur `updated_at` ou un CDC (Change Data Capture). Idempotent : rejouer ne duplique pas.

---

### 17.4 — Setup dbt

**Objectif** : Initialiser un projet dbt branché sur DuckDB.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Installer `dbt-duckdb`
- `dbt init` pour créer la structure du projet
- Configurer `profiles.yml` pour pointer sur `analytics.duckdb`
- `dbt debug` pour vérifier la connexion

---

### 17.5 — Modèles staging

**Objectif** : Nettoyer les données brutes avec des modèles SQL versionnés.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Créer `models/staging/stg_orders.sql` — sélection, renommage, typage
- Créer `models/staging/stg_restaurants.sql`
- Créer `models/staging/stg_menu_items.sql`
- `dbt run` pour matérialiser les modèles

**Concept clé** : staging = couche de nettoyage. On ne touche jamais aux données brutes (`raw`), on crée une vue propre par-dessus.

---

### 17.6 — Modèles marts (KPI métier)

**Objectif** : Calculer les indicateurs métier à partir des données nettoyées.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- `models/marts/mart_revenue_by_restaurant.sql` — CA par restaurant
- `models/marts/mart_orders_per_day.sql` — nombre de commandes par jour
- `models/marts/mart_avg_basket.sql` — panier moyen par restaurant
- `models/marts/mart_top_items.sql` — plats les plus commandés
- `dbt run` pour matérialiser

**Analogie intégration** : les marts sont les données « contrat de sortie » — le format livré au consommateur (Grafana, analyste). Comme un message canonique dans un ESB.

---

### 17.7 — Tests dbt

**Objectif** : Valider les contraintes sur les données transformées.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- `schema.yml` : tests `not_null`, `unique`, `accepted_values` sur les modèles
- `dbt test` pour exécuter les validations
- Faire échouer un test volontairement (insérer une donnée invalide) pour vérifier que le filet fonctionne

**Analogie intégration** : c'est le contrat d'interface sur les données — comme une XSD ou un JSON Schema qui valide le message avant de le transmettre.

---

### 17.8 — Documentation et lineage

**Objectif** : Générer la documentation et la lignée des données automatiquement.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- `dbt docs generate` puis `dbt docs serve`
- Explorer le lineage graph : d'où vient chaque champ, à travers quels modèles
- Ajouter des descriptions dans `schema.yml`

**Analogie intégration** : le lineage c'est la traçabilité de flux — « cette donnée vient de telle table, transformée par tel modèle ». Comme un audit trail dans un ESB.

---

### 17.9 — Script pipeline complet

**Objectif** : Un seul script qui enchaîne tout le pipeline ELT.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- `run_pipeline.py` : dlt extract-load → dbt run → dbt test
- Exécuter manuellement, vérifier que tout passe
- Ce script servira de base pour l'orchestration Airflow

---

### Partie 2 — Orchestration Airflow (avec Docker)

### 17.10 — Installer Airflow

**Objectif** : Lancer Airflow en local via Docker Compose.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Docker Compose avec le template officiel Airflow (LocalExecutor)
- Services : webserver, scheduler, base de métadonnées PostgreSQL
- Accéder à l'UI sur `localhost:8080`
- Augmenter la RAM Docker Desktop à 10-12 Go si nécessaire

---

### 17.11 — Premier DAG

**Objectif** : Comprendre la mécanique Airflow avec un DAG minimal.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Écrire un DAG simple : `BashOperator` qui fait un echo
- Le voir apparaître dans l'UI, le déclencher manuellement
- Comprendre : DAG, task, run, schedule, logs

**Concept clé** : un DAG (Directed Acyclic Graph) est un graphe de tâches avec des dépendances — comme un workflow d'intégration avec des étapes ordonnées.

---

### 17.12 — DAG pipeline ELT

**Objectif** : Orchestrer le pipeline dlt + dbt avec Airflow.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- DAG `resto_elt_pipeline` avec 3 tâches : `dlt_extract_load >> dbt_run >> dbt_test`
- `BashOperator` pour les 3 tâches
- Déclencher manuellement, vérifier les logs de chaque tâche

---

### 17.13 — Planification et retries

**Objectif** : Automatiser l'exécution et gérer les erreurs.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Configurer le schedule : `@daily` ou expression cron
- `retries=2`, `retry_delay=timedelta(minutes=5)`
- Simuler un échec (couper PostgreSQL) et vérifier le retry
- Explorer l'UI : historique des runs, Gantt, durées

**Analogie intégration** : le retry avec idempotence — comme un rejeu de flux après une panne. L'extraction incrémentale + dlt garantit qu'un rejeu ne duplique pas.

---

### 17.14 — Monitoring et alertes

**Objectif** : Surveiller le pipeline et être notifié en cas d'échec.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Configurer les notifications Airflow (email ou callback Python)
- Explorer les métriques dans l'UI : taux de succès, durée moyenne
- Identifier un run en échec, lire les logs, comprendre la cause

---

## Concepts appris

| Concept | Analogie intégration |
|---|---|
| **ELT vs ETL** | Charger d'abord, transformer après (vs transformer en vol) |
| **Chargement incrémental** | Flux delta — poll sur `updated_at`, idempotent |
| **Séparation OLTP / OLAP** | Système opérationnel vs référentiel de reporting |
| **Modèles dbt (staging → marts)** | Mapping de transformation, en SQL versionné |
| **Tests de données** | Contrat d'interface sur les données |
| **Lineage** | Traçabilité de flux — audit trail |
| **DAG Airflow** | Workflow avec dépendances ordonnées |
| **Orchestration** | Ordonnanceur de flux — planification, retries, monitoring |
| **Backfill** | Rejeu de runs passés — rattrapage après panne |

## Prérequis

- PostgreSQL avec des données existantes (restaurants et commandes des phases 1-16)
- Python + uv
- Docker Desktop avec 10-12 Go de RAM (pour Airflow)

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `backend/scripts/elt_pipeline.py` | Pipeline ELT complet : dlt → dbt run → dbt test (exécution locale) |
| `backend/scripts/elt_pipeline_dlt.py` | Extraction dlt seule — appelé par le DAG Airflow |
| `backend/dbt_resto/dbt_project.yml` | Configuration du projet dbt |
| `backend/dbt_resto/profiles.yml` | Profil dbt pour DuckDB (chemin conteneur Airflow) |
| `backend/dbt_resto/models/staging/sources.yml` | Déclaration des sources brutes (schéma raw) |
| `backend/dbt_resto/models/staging/schema.yml` | Tests de données (not_null, unique, accepted_values) |
| `backend/dbt_resto/models/staging/stg_restaurants.sql` | Modèle staging — nettoyage restaurants |
| `backend/dbt_resto/models/staging/stg_menu_items.sql` | Modèle staging — nettoyage items de menu |
| `backend/dbt_resto/models/staging/stg_orders.sql` | Modèle staging — nettoyage commandes |
| `backend/dbt_resto/models/marts/mart_revenue_by_restaurant.sql` | Mart — CA et panier moyen par restaurant |
| `backend/dbt_resto/models/marts/mart_orders_per_day.sql` | Mart — commandes et CA par jour |
| `backend/dbt_resto/models/marts/mart_top_items.sql` | Mart — plats par restaurant |
| `airflow/Dockerfile` | Image Airflow + dlt + dbt |
| `airflow/docker-compose.yml` | Services Airflow (webserver, scheduler, PostgreSQL métadonnées) |
| `airflow/dags/hello_dag.py` | DAG de test — comprendre la mécanique Airflow |
| `airflow/dags/resto_elt_dag.py` | DAG ELT — orchestre dlt → dbt run → dbt test |
| `backend/.gitignore` | Ajout de `data/` (base analytique DuckDB) |
| `backend/pyproject.toml` | Ajout dépendances duckdb, dlt, dbt-duckdb |
| `docs/progression.md` | Ajout phases 17-20 |

## Coût

**0 €** — tout est open-source et local.
