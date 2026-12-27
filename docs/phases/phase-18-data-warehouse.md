# Phase 18 — Data Warehouse & Dashboard (ClickHouse + Grafana)

## Pourquoi cette phase ?

DuckDB est un excellent data warehouse local, mais en production, on utilise des serveurs analytiques dédiés capables de gérer des volumes importants et des requêtes concurrentes. ClickHouse est un data warehouse colonne open-source, rapide et adapté à l'analytique. Cette phase complète le pipeline de la phase 17 en remplaçant DuckDB par ClickHouse et en ajoutant des dashboards de visualisation.

### Analogie intégration

C'est comme passer d'un fichier CSV partagé à un vrai référentiel de données : même contenu, mais avec un système optimisé pour le type de requête (agrégations, séries temporelles), la concurrence d'accès, et la supervision.

## Stack

| Outil | Rôle | Installation |
|---|---|---|
| **ClickHouse** | Data warehouse colonne (OLAP serveur) | Binaire Windows ou WSL |
| **dlt[clickhouse]** | Adapter l'extraction pour charger dans ClickHouse | `pip install dlt[clickhouse]` |
| **dbt-clickhouse** | Adapter les transformations dbt pour ClickHouse | `pip install dbt-clickhouse` |
| **Grafana** | Dashboard et alertes | Installeur Windows ou portable |

## Flux global

```
PostgreSQL ──dlt──▶ ClickHouse (raw) ──dbt──▶ ClickHouse (marts) ──▶ Grafana
                     serveur OLAP              transformation          dashboard
                            │
                   Airflow orchestre (phase 17)
```

## Étapes

### 18.1 — Installer ClickHouse

**Objectif** : Installer le serveur ClickHouse et vérifier qu'il fonctionne.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Installer ClickHouse (binaire natif ou via WSL)
- Créer la base `resto_analytics`
- Créer une table de test, insérer des lignes, requêter
- Comprendre les moteurs de table : `MergeTree` (insert append-only + merge en arrière-plan)

---

### 18.2 — Adapter dlt pour ClickHouse

**Objectif** : Changer la destination du pipeline d'extraction de DuckDB vers ClickHouse.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Installer `dlt[clickhouse]`
- Modifier le pipeline : `destination="clickhouse"` au lieu de `"duckdb"`
- Exécuter, vérifier que les données brutes sont dans ClickHouse

**Concept clé** : même pipeline, destination différente. L'abstraction de dlt permet de changer de cible sans réécrire l'extraction.

---

### 18.3 — Adapter dbt pour ClickHouse

**Objectif** : Faire tourner les mêmes modèles dbt sur ClickHouse.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Installer `dbt-clickhouse`
- Modifier `profiles.yml` pour pointer sur ClickHouse
- Adapter les modèles SQL si nécessaire (syntaxe ClickHouse : moteurs de table, types)
- `dbt run`, `dbt test`

---

### 18.4 — Requêtes analytiques

**Objectif** : Écrire des requêtes analytiques et mesurer les performances.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Top 10 restaurants par CA (ce mois, ce trimestre)
- Évolution hebdomadaire des commandes (série temporelle)
- Distribution des paniers moyens
- Comparer les temps d'exécution : PostgreSQL vs DuckDB vs ClickHouse sur la même requête

---

### 18.5 — Dashboard Grafana

**Objectif** : Créer un dashboard de visualisation branché sur ClickHouse.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Installer Grafana, ajouter la datasource ClickHouse
- Créer des panels : graphique temporel (commandes/jour), barres (top restaurants), KPI tiles (CA total, panier moyen)
- Variables de dashboard : filtre par restaurant, par période

---

### 18.6 — Alerting Grafana

**Objectif** : Configurer des alertes métier.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Créer une alerte : « si le CA quotidien tombe sous X, notifier »
- Configurer un canal de notification (email ou webhook)
- Déclencher l'alerte volontairement pour vérifier qu'elle fonctionne

**Analogie intégration** : c'est de la supervision métier, pas juste technique. On ne surveille pas le CPU — on surveille le chiffre d'affaires.

---

### 18.7 — Comparaison stockage ligne vs colonne

**Objectif** : Comprendre pourquoi le stockage colonne est plus rapide pour l'analytique.

**Statut** : ✅ Fait

**Ce qu'on fait** :
- Même requête d'agrégation sur PostgreSQL (lignes) et ClickHouse (colonnes)
- Mesurer le temps, comparer les plans d'exécution
- Comprendre : compression colonne, lecture sélective, vectorisation

**Analogie intégration** : c'est comme choisir le bon format de message — JSON (lisible, flexible) vs Avro (compact, typé, rapide). Le format est optimisé pour l'usage.

---

## Concepts appris

| Concept | Analogie intégration |
|---|---|
| **Stockage colonne vs ligne** | Format optimisé pour le type de requête |
| **MergeTree** | Insert append-only + merge — comme un write-ahead log |
| **Datasource Grafana** | Connecteur standard — même UI, backends interchangeables |
| **Dashboard** | Vue consolidée pour le métier — reporting en temps quasi réel |
| **Alerting métier** | Supervision business, pas juste technique |
| **Changement de destination** | Abstraction dlt — même extraction, cible différente |

## Fichiers créés / modifiés

| Fichier | Rôle |
|---|---|
| `compose.yaml` | Ajout service ClickHouse (ports 8123/9000, volume) |
| `backend/scripts/elt_clickhouse.py` | Pipeline dlt : PostgreSQL → ClickHouse |
| `backend/dbt_resto/profiles.yml` | Profil dbt pointant sur ClickHouse |
| `backend/dbt_resto/models/staging/sources.yml` | Identifiants tables ClickHouse (préfixe `raw___`) |
| `backend/dbt_resto/models/marts/mart_revenue_by_restaurant.sql` | Config MergeTree + ORDER BY |
| `backend/dbt_resto/models/marts/mart_orders_per_day.sql` | Config MergeTree + ORDER BY |
| `backend/dbt_resto/models/marts/mart_top_items.sql` | Config MergeTree + ORDER BY |
| `backend/pyproject.toml` | Ajout clickhouse-driver, clickhouse-connect, dbt-clickhouse |

## Prérequis

- Phase 17 terminée (pipeline ELT fonctionnel)

## Coût

**0 €** — ClickHouse Community et Grafana OSS sont gratuits.
