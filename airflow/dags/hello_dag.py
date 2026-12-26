"""Premier DAG — comprendre la mécanique Airflow."""
from datetime import datetime

from airflow import DAG
from airflow.operators.bash import BashOperator

with DAG(
    "hello_dag",
    start_date=datetime(2026, 1, 1),
    schedule=None,
    catchup=False,
) as dag:

    hello = BashOperator(
        task_id="dire_bonjour",
        bash_command='echo "Bonjour depuis Airflow !"',
    )

    date = BashOperator(
        task_id="afficher_date",
        bash_command="date",
    )

    hello >> date
