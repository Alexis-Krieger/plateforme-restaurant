"""DAG ELT — orchestre le pipeline dlt + dbt pour la plateforme restaurant."""
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.bash import BashOperator

# Chemin du projet backend dans le conteneur (volume monté)
BACKEND_DIR = "/opt/airflow/backend"
DBT_DIR = f"{BACKEND_DIR}/dbt_resto"

default_args = {
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
}

with DAG(
    "resto_elt_pipeline",
    start_date=datetime(2026, 1, 1),
    schedule="@daily",
    catchup=False,
    default_args=default_args,
) as dag:

    extract_load = BashOperator(
        task_id="dlt_extract_load",
        bash_command=f"cd {BACKEND_DIR} && python scripts/elt_pipeline_dlt.py",
    )

    transform = BashOperator(
        task_id="dbt_run",
        bash_command=f"cd {DBT_DIR} && dbt run --profiles-dir {DBT_DIR}",
    )

    test = BashOperator(
        task_id="dbt_test",
        bash_command=f"cd {DBT_DIR} && dbt test --profiles-dir {DBT_DIR}",
    )

    extract_load >> transform >> test
