"""Pipeline ELT complet : dlt (extract-load) → dbt (transform) → dbt (test)."""
import subprocess
from pathlib import Path

import dlt
from dlt.sources.sql_database import sql_database

# Chemins
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = str(DATA_DIR / "analytics.duckdb")
DBT_DIR = Path(__file__).resolve().parent.parent / "dbt_resto"

# --- Étape 1 : Extract-Load (dlt) ---
print("=== Étape 1 : Extract-Load (dlt) ===")
source = sql_database(
    "postgresql://resto_app:resto_dev_2026@localhost:5432/resto_db",
    table_names=["restaurants", "menu_items", "orders"],
)
source.restaurants.apply_hints(incremental=dlt.sources.incremental("created_at"))
source.menu_items.apply_hints(incremental=dlt.sources.incremental("created_at"))
source.orders.apply_hints(incremental=dlt.sources.incremental("created_at"))

pipeline = dlt.pipeline(
    pipeline_name="resto_elt",
    destination=dlt.destinations.duckdb(DB_PATH),
    dataset_name="raw",
)
info = pipeline.run(source)
print(info)

# --- Étape 2 : Transform (dbt run) ---
print("\n=== Étape 2 : Transform (dbt run) ===")
result = subprocess.run(["uv", "run", "dbt", "run"], cwd=DBT_DIR)
if result.returncode != 0:
    raise RuntimeError("dbt run a échoué")

# --- Étape 3 : Test (dbt test) ---
print("\n=== Étape 3 : Test (dbt test) ===")
result = subprocess.run(["uv", "run", "dbt", "test"], cwd=DBT_DIR)
if result.returncode != 0:
    raise RuntimeError("dbt test a échoué")

print("\n=== Pipeline terminé avec succès ===")