"""Pipeline ELT : PostgreSQL → ClickHouse via dlt (extract-load)."""

from pathlib import Path

import dlt
from dlt.sources.sql_database import sql_database

# Source : PostgreSQL (OLTP)
source = sql_database(
    "postgresql://resto_app:resto_dev_2026@localhost:5432/resto_db",
    table_names=["restaurants", "menu_items", "orders"],
)

# Chargement incrémental sur created_at
source.restaurants.apply_hints(incremental=dlt.sources.incremental("created_at"))
source.menu_items.apply_hints(incremental=dlt.sources.incremental("created_at"))
source.orders.apply_hints(incremental=dlt.sources.incremental("created_at"))

# Destination : ClickHouse (OLAP) — sans SSL, ports natif 9000 + HTTP 8123
pipeline = dlt.pipeline(
    pipeline_name="resto_clickhouse",
    destination=dlt.destinations.clickhouse(
        credentials={
            "host": "localhost",
            "port": 9000,
            "http_port": 8123,
            "username": "default",
            "password": "",
            "database": "resto_analytics",
            "secure": 0,
        }
    ),
    dataset_name="raw",
)

info = pipeline.run(source)
print(info)
