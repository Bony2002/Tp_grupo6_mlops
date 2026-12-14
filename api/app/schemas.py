"""Contrato JSON documentado automáticamente en /docs."""

from datetime import date
from typing import Literal
from pydantic import BaseModel, Field


ModelName = Literal["top_ctr", "top_product"]


class Product(BaseModel):
    product_id: str
    rank: int = Field(ge=1, le=20)
    score: float | None = Field(default=None, allow_inf_nan=False)


class RecommendationsResponse(BaseModel):
    advertiser_id: str
    model: ModelName
    date: date
    recommendations: list[Product]


class ModelRecommendations(BaseModel):
    model: ModelName
    recommendations: list[Product]


class HistoryDay(BaseModel):
    date: date
    models: list[ModelRecommendations]


class HistoryResponse(BaseModel):
    advertiser_id: str
    start_date: date
    end_date: date
    days: list[HistoryDay]


class ModelStats(BaseModel):
    advertiser_count: int
    recommendation_count: int


class ModelOverlap(BaseModel):
    advertiser_id: str
    common_products: int
    union_products: int
    jaccard: float


class StatsResponse(BaseModel):
    date: date
    advertiser_count: int
    recommendation_count: int
    by_model: dict[ModelName, ModelStats]
    model_overlap: list[ModelOverlap]
