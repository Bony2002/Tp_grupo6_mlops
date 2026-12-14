"""Integración opcional con una BD de prueba.

Requiere TEST_POSTGRES_DSN explícito con permisos CREATE SCHEMA; crea un esquema
aleatorio y lo elimina al terminar. Nunca usar la BD compartida ni RDS de entrega.
Ejemplo: TEST_POSTGRES_DSN='host=localhost dbname=adtech_test user=test password=test sslmode=disable' pytest tests/test_postgres.py
"""

from datetime import date
import os
import uuid

import pytest
import psycopg2
from psycopg2 import sql
from psycopg2.extensions import parse_dsn
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import read_connection
from app.repository import RecommendationRepository
from app.main import app, get_settings


@pytest.fixture
def postgres_settings():
    dsn = os.getenv("TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("TEST_POSTGRES_DSN no configurado: integración PostgreSQL no ejecutada")
    parsed = parse_dsn(dsn)
    schema = "test_adtech_" + uuid.uuid4().hex
    admin = psycopg2.connect(dsn)
    admin.autocommit = True
    try:
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            cursor.execute(sql.SQL("""
                CREATE TABLE {}.recommendations (
                    advertiser_id TEXT NOT NULL,
                    model TEXT NOT NULL CHECK (model IN ('top_ctr', 'top_product')),
                    date DATE NOT NULL,
                    product_id TEXT NOT NULL,
                    rank INTEGER NOT NULL CHECK (rank BETWEEN 1 AND 20),
                    score DOUBLE PRECISION,
                    PRIMARY KEY (date, advertiser_id, model, rank)
                )
            """).format(sql.Identifier(schema)))
            cursor.execute(sql.SQL("INSERT INTO {}.recommendations VALUES (%s, %s, %s, %s, %s, %s)").format(sql.Identifier(schema)),
                           ("adv1", "top_ctr", date(2026, 12, 11), "p1", 1, 0.1))
        yield Settings(
            pg_host=parsed.get("host", "localhost"), pg_port=int(parsed.get("port", 5432)),
            pg_database=parsed.get("dbname", ""), pg_user=parsed.get("user", ""),
            pg_password=parsed.get("password", ""), pg_sslmode=parsed.get("sslmode", "require"),
            pg_sslrootcert=parsed.get("sslrootcert", ""), db_schema=schema,
        )
    finally:
        with admin.cursor() as cursor:
            cursor.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema)))
        admin.close()


def test_real_repository_and_readonly(postgres_settings):
    repo = RecommendationRepository(postgres_settings)
    repo.ready()
    day = date(2026, 12, 11)
    rows = repo.read_range(day, day, "adv1", "top_ctr")
    assert len(rows) == 1
    assert rows[0].product_id == "p1"
    assert repo.read_range(day, day, "adv1' OR '1'='1", "top_ctr") == []
    with pytest.raises(psycopg2.errors.ReadOnlySqlTransaction):
        with read_connection(postgres_settings) as connection:
            with connection.cursor() as cursor:
                cursor.execute(sql.SQL("DELETE FROM {}.recommendations").format(sql.Identifier(postgres_settings.db_schema)))


def test_http_routes_with_real_postgres(postgres_settings, monkeypatch):
    """Recorre HTTP -> SQL -> PostgreSQL usando ambos modelos y límites de fecha."""
    from datetime import timedelta
    day = date(2026, 12, 11)
    rows = [
        ("adv1", "top_product", day, "p1", 1, 10.0),
        ("adv1", "top_product", day, "p2", 2, 7.0),
        ("adv1", "top_ctr", day - timedelta(days=1), "p3", 1, 0.2),
        ("adv1", "top_ctr", day - timedelta(days=6), "p4", 1, 0.3),
        ("adv1", "top_ctr", day - timedelta(days=7), "outside", 1, 0.4),
        ("adv1", "top_ctr", day + timedelta(days=1), "future", 1, 0.5),
        ("adv2", "top_ctr", day, "other", 1, 0.6),
    ]
    connection = psycopg2.connect(os.environ["TEST_POSTGRES_DSN"])
    try:
        with connection, connection.cursor() as cursor:
            cursor.executemany(
                sql.SQL("INSERT INTO {}.recommendations VALUES (%s,%s,%s,%s,%s,%s)").format(
                    sql.Identifier(postgres_settings.db_schema)
                ), rows,
            )
    finally:
        connection.close()
    monkeypatch.setattr(Settings, "today", lambda self: day)
    app.dependency_overrides[get_settings] = lambda: postgres_settings
    try:
        with TestClient(app) as client:
            assert client.get("/ready").status_code == 200
            response = client.get("/recommendations/adv1/TopProduct")
            assert response.status_code == 200
            assert [p["product_id"] for p in response.json()["recommendations"]] == ["p1", "p2"]
            assert client.get("/recommendations/unknown/top_ctr").status_code == 404
            history = client.get("/history/adv1/").json()
            assert [d["date"] for d in history["days"]] == ["2026-12-11", "2026-12-10", "2026-12-05"]
            stats = client.get("/stats/").json()
            assert stats["advertiser_count"] == 2
            assert stats["recommendation_count"] == 4
            assert stats["model_overlap"] == [{"advertiser_id": "adv1", "common_products": 1, "union_products": 2, "jaccard": 0.5}]
            assert client.get("/recommendations/adv1/top_ctr?as_of=2026-12-10").json()["recommendations"][0]["product_id"] == "p3"
        repo = RecommendationRepository(postgres_settings)
        assert repo.latest_date(day, "adv1") == day
        assert repo.latest_date(day, "unknown") is None
    finally:
        app.dependency_overrides.clear()
