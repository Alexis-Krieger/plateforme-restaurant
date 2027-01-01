# Notes consolidation — Pipeline data

Scripts ELT (dlt), modèles dbt (staging + marts), DAGs Airflow.

---

## Vue d'ensemble

```
PostgreSQL           dlt            ClickHouse          dbt             ClickHouse
 (OLTP)           (Extract)         (raw)           (Transform)        (marts)
+-----------+     +-------+     +-------------+     +-------+     +----------------+
| restaurants| --> |       | --> | raw___      | --> |       | --> | mart_revenue   |
| menu_items | --> |  dlt  | --> | raw___      | --> |  dbt  | --> | mart_orders    |
| orders     | --> |       | --> | raw___      | --> |       | --> | mart_top_items |
+-----------+     +-------+     +-------------+     +-------+     +----------------+
                  incremental                       ref()/source()
                  (created_at)                      schema.yml tests
```

- **dlt** = Extract-Load. Lit PostgreSQL, écrit dans la base analytique (DuckDB ou ClickHouse)
- **dbt** = Transform. SQL sur la base analytique : nettoyage (staging) puis agrégations (marts)
- Séparation ELT : le T se fait APRÈS le chargement, dans la base de destination

---

## elt_pipeline.py — Pipeline complet (3 étapes)

Orchestre tout le pipeline en local :

1. **Extract-Load** (dlt) — `pipeline.run(source)` lit PostgreSQL, écrit dans DuckDB
2. **Transform** (dbt run) — lance les modèles SQL via subprocess
3. **Test** (dbt test) — vérifie les contraintes de qualité

```python
source = sql_database(
    "postgresql://resto_app:...@localhost:5432/resto_db",
    table_names=["restaurants", "menu_items", "orders"],
)
```

- `sql_database()` = connecteur dlt prêt à l'emploi pour PostgreSQL
- `table_names` = liste explicite des 3 tables à extraire

```python
source.restaurants.apply_hints(incremental=dlt.sources.incremental("created_at"))
```

- **Chargement incrémental** : 1er run = tout, runs suivants = seulement les nouvelles lignes (created_at > dernier max connu)
- dlt stocke le "high watermark" dans ses métadonnées = curseur de rejeu

```python
pipeline = dlt.pipeline(
    pipeline_name="resto_elt",
    destination=dlt.destinations.duckdb(DB_PATH),
    dataset_name="raw",
)
```

- Destination = DuckDB (fichier local `backend/data/analytics.duckdb`)
- `dataset_name="raw"` = schéma dans DuckDB où les tables brutes atterrissent

---

## elt_pipeline_dlt.py — Extraction seule (pour Airflow)

Version allégée : seulement l'Extract-Load, pas le Transform. Airflow orchestre les étapes séparément :

```
DAG Airflow :
  Task 1 : elt_pipeline_dlt.py  (Extract-Load)
  Task 2 : dbt run              (Transform)
  Task 3 : dbt test             (Test)
```

- Chaque tâche est indépendante et rejouable
- `host.docker.internal` au lieu de `localhost` — Airflow tourne dans Docker, doit atteindre le PostgreSQL de la machine hôte

---

## elt_clickhouse.py — Variante ClickHouse

Même extraction, destination ClickHouse au lieu de DuckDB :

```
DuckDB       = SQLite pour l'analytique  (1 fichier, 1 utilisateur)
ClickHouse   = PostgreSQL pour l'analytique (serveur, N utilisateurs)
```

- Port 9000 = protocole natif ClickHouse (binaire, rapide)
- Port 8123 = protocole HTTP (pour Grafana, outils web)
- `secure: 0` = pas de TLS (dev local)
- Source dlt identique — seule la destination change (connecteurs interchangeables)

---

## dbt_project.yml + profiles.yml — Configuration dbt

- `profile: dbt_resto` dans le projet pointe vers la connexion dans profiles.yml
- profiles.yml configure la connexion à ClickHouse (localhost:8123, resto_analytics)
- dbt ne touche jamais PostgreSQL — il travaille uniquement sur la base analytique

---

## sources.yml — Déclaration des tables brutes

```yaml
tables:
  - name: restaurants
    identifier: "raw___restaurants"
```

- Mapping entre nom court (`restaurants`) et nom réel dans ClickHouse (`raw___restaurants`)
- Le triple underscore `___` est la convention de nommage dlt : `dataset___table`
- C'est un contrat d'interface : dbt s'attend à trouver ces tables avec ces noms

---

## schema.yml — Tests de qualité

Tests déclaratifs sur les modèles staging :

| Modèle | Colonne | Tests |
|---|---|---|
| stg_restaurants | restaurant_id | unique, not_null |
| stg_restaurants | restaurant_name | not_null |
| stg_orders | order_id | unique, not_null |
| stg_orders | total, status | not_null |
| stg_orders | status | accepted_values (pending, confirmed, delivered, cancelled) |
| stg_menu_items | item_id | unique, not_null |
| stg_menu_items | price | not_null |

- `dbt test` vérifie ces contraintes après la transformation
- Contrôle de cohérence post-chargement : si un status inconnu apparait, le pipeline le signale

---

## Modèles staging — Nettoyage (stg_*.sql)

Les 3 modèles staging renomment les colonnes pour un vocabulaire métier uniforme :

```
PostgreSQL (brut)              dbt staging (nettoyé)
-----------------              --------------------
id                    -->      restaurant_id / order_id / item_id
name                  -->      restaurant_name / item_name
```

- `{{ source('raw', 'restaurants') }}` = templating Jinja, dbt remplace par le vrai nom de table
- Pas de logique métier ici — juste du renommage et de la sélection de colonnes

---

## Modèles marts — Agrégations métier (mart_*.sql)

**mart_revenue_by_restaurant** : CA par restaurant (nb_commandes, chiffre_affaires, panier_moyen)
**mart_orders_per_day** : activité quotidienne (nb_commandes, CA par jour)
**mart_top_items** : catalogue des plats par restaurant (nom, prix, trié par prix décroissant)

```python
{{ config(materialized='table', order_by='(...)', engine='MergeTree()') }}
```

- `materialized='table'` = dbt crée une vraie table (pas une vue). Agrégations pré-calculées, lectures rapides
- `engine='MergeTree()'` = moteur de stockage ClickHouse, optimisé pour les lectures analytiques
- `order_by` = ordre physique des données sur disque

---

## ref() vs source()

```
source('raw', 'restaurants')  = pointe vers une table brute (chargée par dlt)
ref('stg_orders')             = pointe vers un autre modèle dbt
```

- `ref()` crée un graphe de dépendances : dbt exécute les staging AVANT les marts
- Graphe : source (raw) --> staging --> marts

---

## DAGs Airflow — Orchestration

### hello_dag.py — Premier DAG (apprentissage)

DAG de test : 2 tâches en séquence (echo + date).

- **DAG** (Directed Acyclic Graph) = graphe de tâches avec un ordre d'exécution, sans boucle
- `with DAG(...) as dag:` = contexte, toutes les tâches dedans appartiennent à ce DAG
- `schedule=None` = pas de planification auto, lancement manuel
- `catchup=False` = ne rattrape pas les exécutions passées
- `hello >> date` = opérateur de dépendance Airflow ("d'abord hello, PUIS date")
- `BashOperator` = exécute une commande bash

### resto_elt_dag.py — DAG ELT de production

Orchestre le pipeline data en 3 tâches :

```
dlt_extract_load  -->  dbt_run  -->  dbt_test
  (PostgreSQL           (staging      (unique,
   --> ClickHouse)       + marts)      not_null...)
```

- `BACKEND_DIR = "/opt/airflow/backend"` — chemin dans le conteneur Docker Airflow (volume monté)
- `retries: 2, retry_delay: 2 min` — rejeu automatique en cas d'erreur
- `schedule="@daily"` — exécution quotidienne (minuit UTC)
- `extract_load >> transform >> test` — chaîne de dépendances. Si l'extraction échoue, dbt ne se lance pas

### Airflow vs script tout-en-un

| elt_pipeline.py (tout-en-un) | Airflow DAG |
|---|---|
| 1 script monolithique | 3 tâches indépendantes |
| Si dbt échoue, tout relancer | Relancer seulement dbt |
| Pas de visibilité | UI web (historique, logs, alertes) |
| Pas de retry auto | retries=2, retry_delay=2min |
| Pas de scheduling | schedule="@daily" |

### Analogie intégration

- **dlt** = connecteur source + chargement (comme un flux Pentaho "Table Input --> Table Output")
- **dbt** = transformations SQL post-chargement (comme les requêtes de consolidation)
- **schema.yml** = contrôles de cohérence (rejets si contrainte violée)
- **incremental** = curseur de rejeu (ne recharge que le delta)
- **sources.yml** = contrat d'interface (noms des tables attendues)
- **Airflow** = orchestrateur de flux (comme le scheduler de Blueway/Talend avec retry, dépendances et monitoring)
