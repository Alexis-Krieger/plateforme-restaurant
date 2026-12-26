"""Extraction dlt seule — appelé par le DAG Airflow."""
from pathlib import Path

import dlt
from dlt.sources.sql_database import sql_database

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = str(DATA_DIR / "analytics.duckdb")

source = sql_database(
    "postgresql://resto_app:resto_dev_2026@host.docker.internal:5432/resto_db",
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
