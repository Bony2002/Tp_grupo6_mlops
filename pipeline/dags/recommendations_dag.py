from datetime import datetime

from airflow.sdk import dag, task

from adtech import tasks


@dag(
    dag_id="adtech_recommendations",
    schedule="@daily",
    start_date=datetime(2026, 11, 15),  # first day in the data
    catchup=True,                       # backfill so /history/ has 7 days
    max_active_runs=1,                  # t2.small has little RAM
)
def adtech_recommendations():

    @task
    def filtrar_datos(ds=None):
        tasks.filtrar_datos(ds)

    @task
    def top_ctr(ds=None):
        tasks.top_ctr(ds)

    @task
    def top_product(ds=None):
        tasks.top_product(ds)

    @task
    def db_writing(ds=None):
        tasks.db_writing(ds)

    filtered = filtrar_datos()
    filtered >> [top_ctr(), top_product()] >> db_writing()


adtech_recommendations()
