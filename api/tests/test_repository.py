"""Contrato de consultas y cierre de conexiones usando dobles del driver."""

from datetime import date
from unittest.mock import MagicMock, patch

import psycopg2
import pytest

from app.config import Settings
from app.db import read_connection
from app.repository import RecommendationRepository


DAY = date(2026, 12, 11)


def test_repository_uses_real_columns_and_separate_query_parameters():
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [("adv1", "top_ctr", DAY, "p1", 1, 0.25)]
    with patch("app.repository.read_connection") as read:
        read.return_value.__enter__.return_value = connection
        repo = RecommendationRepository(Settings())
        unsafe_adv = "adv1' OR '1'='1"
        rows = repo.read_range(DAY, DAY, unsafe_adv, "top_ctr")
        query, params = cursor.execute.call_args.args
        assert params == [DAY, DAY, unsafe_adv, "top_ctr"]
        assert unsafe_adv not in repr(query)
        assert "date AS recommendation_date" in repr(query)
        assert "date BETWEEN %s AND %s" in repr(query)
        assert rows[0].product_id == "p1"


def test_latest_date_is_bounded_and_optional_advertiser_is_parameterized():
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (DAY,)
    with patch("app.repository.read_connection") as read:
        read.return_value.__enter__.return_value = connection
        result = RecommendationRepository(Settings()).latest_date(DAY, "adv1")
        query, params = cursor.execute.call_args.args
        assert "MAX(date)" in repr(query)
        assert "date <= %s" in repr(query)
        assert params == [DAY, "adv1"]
        assert result == DAY


def test_connection_is_readonly_and_closed_after_error():
    settings = Settings(pg_host="localhost", pg_database="test", pg_user="reader", pg_password="test")
    connection = MagicMock()
    connection.__exit__.return_value = False
    with patch("app.db.psycopg2.connect", return_value=connection):
        with pytest.raises(psycopg2.OperationalError):
            with read_connection(settings):
                raise psycopg2.OperationalError("temporary failure")
    connection.set_session.assert_called_once_with(readonly=True, isolation_level="REPEATABLE READ")
    connection.close.assert_called_once()
