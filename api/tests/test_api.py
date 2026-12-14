"""Contrato HTTP con repositorio controlado, sin conectarse a PostgreSQL."""

from datetime import date, timedelta
import pytest
import psycopg2
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app, get_repository, get_settings
from app.service import RecommendationRow


DAY = date(2026, 12, 11)


class FixedSettings(Settings):
    def today(self):
        return DAY


class FakeRepository:
    def __init__(self):
        self.rows = [
            RecommendationRow("adv1", "top_ctr", DAY, "p2", 2, 0.2),
            RecommendationRow("adv1", "top_ctr", DAY, "p1", 1, 0.3),
            RecommendationRow("adv1", "top_product", DAY, "p1", 1, 10.0),
            RecommendationRow("adv1", "top_ctr", DAY-timedelta(days=6), "old", 1, 0.1),
            RecommendationRow("adv1", "top_ctr", DAY-timedelta(days=7), "too-old", 1, 0.1),
        ]
        self.calls = []
        self.error = False

    def read_range(self, start_date, end_date, advertiser_id=None, model=None):
        self.calls.append((start_date, end_date, advertiser_id, model))
        if self.error:
            raise psycopg2.OperationalError("must-not-leak-password")
        return [r for r in self.rows if start_date <= r.recommendation_date <= end_date
                and (advertiser_id is None or r.advertiser_id == advertiser_id)
                and (model is None or r.model == model)]

    def ready(self):
        if self.error:
            raise psycopg2.OperationalError("must-not-leak-password")

    def latest_date(self, not_after, advertiser_id=None):
        if self.error:
            raise psycopg2.OperationalError("must-not-leak-password")
        dates = [r.recommendation_date for r in self.rows if r.recommendation_date <= not_after
                 and (advertiser_id is None or r.advertiser_id == advertiser_id)]
        return max(dates, default=None)


@pytest.fixture
def api():
    repository = FakeRepository()
    app.dependency_overrides[get_repository] = lambda: repository
    app.dependency_overrides[get_settings] = lambda: FixedSettings()
    try:
        with TestClient(app) as client:
            yield client, repository
    finally:
        app.dependency_overrides.clear()


def test_recommendations_default_today_and_case_insensitive_model(api):
    client, repository = api
    response = client.get("/recommendations/adv1/topctr")
    assert response.status_code == 200
    assert response.json() == {
        "advertiser_id": "adv1", "model": "top_ctr", "date": "2026-12-11",
        "recommendations": [
            {"product_id": "p1", "rank": 1, "score": 0.3},
            {"product_id": "p2", "rank": 2, "score": 0.2},
        ],
    }
    assert repository.calls[-1] == (DAY, DAY, "adv1", "top_ctr")


def test_no_silent_fallback_and_optional_date(api):
    client, _ = api
    assert client.get("/recommendations/adv1/TopCTR?as_of=2026-12-10").status_code == 404
    response = client.get("/recommendations/adv1/TopCTR?as_of=2026-12-05")
    assert response.status_code == 200
    assert response.json()["recommendations"][0]["product_id"] == "old"


@pytest.mark.parametrize("url", ["/recommendations/adv1/unknown", "/stats/?as_of=not-a-date", "/history/adv1/?as_of=0001-01-01"])
def test_invalid_request_is_422(api, url):
    client, repository = api
    assert client.get(url).status_code == 422
    assert repository.calls == []


def test_history_uses_seven_calendar_days_and_both_models(api):
    client, repository = api
    response = client.get("/history/adv1/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["start_date"] == "2026-12-05"
    assert payload["end_date"] == "2026-12-11"
    assert [day["date"] for day in payload["days"]] == ["2026-12-11", "2026-12-05"]
    assert len(payload["days"][0]["models"]) == 2
    assert repository.calls[-1] == (DAY-timedelta(days=6), DAY, "adv1", None)
    assert client.get("/history/unknown/").json()["days"] == []


def test_stats_counts_and_overlap(api):
    client, _ = api
    response = client.get("/stats/")
    assert response.status_code == 200
    payload = response.json()
    assert payload["advertiser_count"] == 1
    assert payload["recommendation_count"] == 3
    assert payload["model_overlap"][0]["jaccard"] == 0.5


def test_database_failure_503_without_secret_and_health_independent(api):
    client, repository = api
    repository.error = True
    for path in ("/recommendations/adv1/TopCTR", "/history/adv1/", "/stats/", "/ready"):
        response = client.get(path)
        assert response.status_code == 503
        assert "must-not-leak-password" not in response.text
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").json() == {"status": "ok"}


def test_openapi_contains_assignment_routes(api):
    client, _ = api
    paths = client.get("/openapi.json").json()["paths"]
    assert "/recommendations/{advertiser_id}/{model}" in paths
    assert "/history/{advertiser_id}/" in paths
    assert "/stats/" in paths


def test_latest_policy_is_per_advertiser_for_routes_and_global_for_stats(api):
    client, repository = api
    old = DAY-timedelta(days=2)
    repository.rows = [
        RecommendationRow("adv1", "top_ctr", old, "old", 1, 0.1),
        RecommendationRow("adv2", "top_ctr", DAY, "today", 1, 0.1),
        RecommendationRow("adv1", "top_ctr", DAY+timedelta(days=1), "future", 1, 0.1),
    ]
    assert client.get("/recommendations/adv1/top_ctr").status_code == 404
    app.dependency_overrides[get_settings] = lambda: FixedSettings(api_date_policy="latest")
    result = client.get("/recommendations/adv1/top_ctr")
    assert result.status_code == 200
    assert result.json()["date"] == old.isoformat()
    assert client.get("/history/adv1/").json()["end_date"] == old.isoformat()
    assert client.get("/stats/").json()["date"] == DAY.isoformat()
    assert client.get("/recommendations/adv1/top_product").status_code == 404
    assert client.get("/recommendations/adv1/top_ctr?as_of=2026-12-11").status_code == 404
    assert client.get("/history/adv1/?as_of=2026-12-11").json()["end_date"] == DAY.isoformat()
