"""Reglas de respuesta independientes de HTTP y de PostgreSQL."""

from dataclasses import dataclass
from datetime import date, timedelta


MODELS = ("top_ctr", "top_product")


def select_date(today: date, as_of: date | None, policy: str, latest: date | None = None) -> date:
    """Una fecha explícita prevalece; latest nunca entrega datos futuros."""
    if as_of is not None:
        return as_of
    if policy == "latest" and latest is not None and latest <= today:
        return latest
    return today


def normalize_model(model: str) -> str:
    for canonical in MODELS:
        if model.casefold().replace("_", "") == canonical.replace("_", ""):
            return canonical
    raise ValueError("Modelo inválido: usar top_ctr o top_product (también TopCTR o TopProduct)")


@dataclass(frozen=True)
class RecommendationRow:
    advertiser_id: str
    model: str
    recommendation_date: date
    product_id: str
    rank: int
    score: float | None = None


def products(rows: list[RecommendationRow]) -> list[dict]:
    return [
        {"product_id": row.product_id, "rank": row.rank, "score": row.score}
        for row in sorted(rows, key=lambda item: (item.rank, item.product_id))
    ]


def recommendations_response(
    advertiser_id: str, model: str, day: date, rows: list[RecommendationRow]
) -> dict:
    selected = [
        row for row in rows
        if row.advertiser_id == advertiser_id
        and row.model == model and row.recommendation_date == day
    ]
    return {
        "advertiser_id": advertiser_id,
        "model": model,
        "date": day,
        "recommendations": products(selected),
    }


def history_response(advertiser_id: str, end_date: date, rows: list[RecommendationRow]) -> dict:
    start_date = end_date - timedelta(days=6)
    selected = [
        row for row in rows
        if row.advertiser_id == advertiser_id
        and start_date <= row.recommendation_date <= end_date
    ]
    days = []
    for day in sorted({row.recommendation_date for row in selected}, reverse=True):
        models = []
        for model in MODELS:
            model_rows = [
                row for row in selected if row.recommendation_date == day and row.model == model
            ]
            if model_rows:
                models.append({"model": model, "recommendations": products(model_rows)})
        days.append({"date": day, "models": models})
    return {"advertiser_id": advertiser_id, "start_date": start_date, "end_date": end_date, "days": days}


def stats_response(day: date, rows: list[RecommendationRow]) -> dict:
    selected = [row for row in rows if row.recommendation_date == day]
    advertisers = {row.advertiser_id for row in selected}
    by_model = {}
    sets = {}
    for model in MODELS:
        model_rows = [row for row in selected if row.model == model]
        by_model[model] = {
            "advertiser_count": len({row.advertiser_id for row in model_rows}),
            "recommendation_count": len(model_rows),
        }
        for row in model_rows:
            sets.setdefault((row.advertiser_id, model), set()).add(row.product_id)
    overlap = []
    for advertiser in sorted(advertisers):
        first = sets.get((advertiser, "top_ctr"))
        second = sets.get((advertiser, "top_product"))
        # No medir como coincidencia cero la falta de resultados de uno de los modelos.
        if first is not None and second is not None:
            common = len(first & second)
            union = len(first | second)
            overlap.append({
                "advertiser_id": advertiser,
                "common_products": common,
                "union_products": union,
                "jaccard": common / union,
            })
    return {
        "date": day,
        "advertiser_count": len(advertisers),
        "recommendation_count": len(selected),
        "by_model": by_model,
        "model_overlap": overlap,
    }
