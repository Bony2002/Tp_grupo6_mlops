"""Único módulo que conoce el esquema de recomendaciones en PostgreSQL."""

from datetime import date
from psycopg2 import sql

from app.config import Settings
from app.db import read_connection
from app.service import RecommendationRow


COLUMNS = "advertiser_id, model, date AS recommendation_date, product_id, rank, score"


class RecommendationRepository:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _table(self):
        # Los identificadores no son parámetros %s: se escapan con Identifier.
        return sql.Identifier(self.settings.db_schema, self.settings.db_table)

    def ready(self) -> None:
        query = sql.SQL("SELECT " + COLUMNS + " FROM {} LIMIT 0").format(self._table())
        with read_connection(self.settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute(query)

    def latest_date(self, not_after: date, advertiser_id: str | None = None) -> date | None:
        conditions = [sql.SQL("date <= %s")]
        values = [not_after]
        if advertiser_id is not None:
            conditions.append(sql.SQL("advertiser_id = %s"))
            values.append(advertiser_id)
        query = sql.SQL("SELECT MAX(date) FROM {} WHERE {}").format(
            self._table(), sql.SQL(" AND ").join(conditions)
        )
        with read_connection(self.settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, values)
                return cursor.fetchone()[0]

    def read_range(
        self, start_date: date, end_date: date,
        advertiser_id: str | None = None, model: str | None = None,
    ) -> list[RecommendationRow]:
        conditions = [sql.SQL("date BETWEEN %s AND %s")]
        values = [start_date, end_date]
        if advertiser_id is not None:
            conditions.append(sql.SQL("advertiser_id = %s"))
            values.append(advertiser_id)
        if model is not None:
            conditions.append(sql.SQL("model = %s"))
            values.append(model)
        query = sql.SQL("SELECT " + COLUMNS + " FROM {} WHERE {} ORDER BY date DESC, advertiser_id, model, rank").format(
            self._table(), sql.SQL(" AND ").join(conditions)
        )
        with read_connection(self.settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, values)
                return [RecommendationRow(*row) for row in cursor.fetchall()]
