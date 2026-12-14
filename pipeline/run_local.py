"""Run the whole pipeline for one day without Airflow.

    cd pipeline
    DATA_ROOT=../data/local python run_local.py 2026-12-01 [--no-db]

db_writing needs PG_* env vars and a running Postgres (docker compose up db).
Lives outside dags/ on purpose: Airflow imports every file in dags/.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "dags"))  # same as Airflow does

from adtech import tasks  # noqa: E402

if __name__ == "__main__":
    ds = sys.argv[1]
    tasks.filtrar_datos(ds)
    tasks.top_ctr(ds)
    tasks.top_product(ds)
    if "--no-db" not in sys.argv:
        tasks.db_writing(ds)
    print(f"Done for {ds}")
