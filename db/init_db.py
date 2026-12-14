"""Prepare a fresh Postgres for the TP. Safe to run more than once.

Run it from a machine that can reach the database. On AWS that is the EC2
instance, because the RDS instance is not publicly accessible:

    export PG_HOST=<rds-endpoint> PG_USER=postgres PG_PASSWORD=... PG_DB=adtech
    python db/init_db.py

What it does:
  1. Creates the PG_DB database (recommendations) and the `airflow` database
     (Airflow metadata), if they don't exist yet.
  2. Creates the recommendations table in PG_DB from schema.sql.
"""
import os
from contextlib import closing

import psycopg2

SCHEMA_FILE = os.path.join(os.path.dirname(__file__), "schema.sql")
AIRFLOW_DB = "airflow"


def connect(dbname):
    return psycopg2.connect(
        host=os.environ["PG_HOST"],
        port=os.environ.get("PG_PORT", 5432),
        dbname=dbname,
        user=os.environ["PG_USER"],
        password=os.environ["PG_PASSWORD"],
    )


def create_database(name):
    # "postgres" is the database every Postgres server has, so we can connect
    # to it even before ours exist.
    with closing(connect("postgres")) as conn:
        conn.autocommit = True  # CREATE DATABASE can't run inside a transaction
        with conn.cursor() as cur:
            cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
            if cur.fetchone():
                print(f"Database '{name}' already exists")
                return
            cur.execute(f'CREATE DATABASE "{name}"')
            print(f"Created database '{name}'")


def create_tables(dbname):
    with open(SCHEMA_FILE) as f:
        schema = f.read()
    with closing(connect(dbname)) as conn:
        with conn, conn.cursor() as cur:
            cur.execute(schema)
    print(f"Tables ready in '{dbname}'")


if __name__ == "__main__":
    app_db = os.environ["PG_DB"]
    create_database(app_db)
    create_database(AIRFLOW_DB)
    create_tables(app_db)
