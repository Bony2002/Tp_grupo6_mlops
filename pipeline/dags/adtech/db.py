"""Write side of the database (used by the pipeline).

The read side lives in api/app/repository.py. Both connect with the PG_* env
vars and share the table defined in db/schema.sql.
"""
import os
from contextlib import closing

import psycopg2
import psycopg2.extras


def get_conn():
    return psycopg2.connect(
        host=os.environ["PG_HOST"],
        port=os.environ.get("PG_PORT", 5432),
        dbname=os.environ["PG_DB"],
        user=os.environ["PG_USER"],
        password=os.environ["PG_PASSWORD"],
    )


def replace_recommendations(ds, rows):
    """Replace all the recommendations of day `ds` with `rows`.

    rows: list of (advertiser_id, model, rank, product_id, score) tuples.

    Delete + insert run in one transaction, so re-running a day never
    duplicates rows and a failure leaves the previous data untouched.
    """
    rows = [(ds, *row) for row in rows]
    with closing(get_conn()) as conn:
        with conn, conn.cursor() as cur:  # commits on success, rolls back on error
            cur.execute("DELETE FROM recommendations WHERE date = %s", (ds,))
            psycopg2.extras.execute_values(
                cur,
                "INSERT INTO recommendations"
                " (date, advertiser_id, model, rank, product_id, score) VALUES %s",
                rows,
            )
    return len(rows)
