"""Entradas HTTP del punto 2. No calcula ni escribe recomendaciones."""

from datetime import date, timedelta
from functools import lru_cache
import logging

import psycopg2
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse

from app.config import ConfigurationError, Settings
from app.repository import RecommendationRepository
from app.schemas import HistoryResponse, RecommendationsResponse, StatsResponse
from app.service import history_response, normalize_model, recommendations_response, select_date, stats_response


app = FastAPI(title="AdTech — API de recomendaciones", version="1.0.0")
logger = logging.getLogger("adtech.api")


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()


def get_repository(settings: Settings = Depends(get_settings)) -> RecommendationRepository:
    return RecommendationRepository(settings)


def requested_date(
    as_of: date | None = Query(default=None, ge=date(1, 1, 7), description="Fecha exacta. Si se omite, se aplica API_DATE_POLICY (today por defecto)."),
) -> date | None:
    return as_of


def resolve_date(as_of, settings, repository, advertiser_id=None):
    today = settings.today()
    latest = None
    if as_of is None and settings.api_date_policy == "latest":
        latest = repository.latest_date(today, advertiser_id=advertiser_id)
    return select_date(today, as_of, settings.api_date_policy, latest)


def canonical_model(model: str = Path(min_length=1, max_length=32)) -> str:
    try:
        return normalize_model(model)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.exception_handler(psycopg2.Error)
async def database_error(_request: Request, exc: psycopg2.Error):
    # No registrar el mensaje del driver, que puede contener información de conexión.
    logger.error("Error de base de datos: %s", type(exc).__name__)
    return JSONResponse(status_code=503, content={"detail": "Base de datos no disponible o contrato de tablas incompatible."})


@app.exception_handler(ConfigurationError)
async def configuration_error(_request: Request, exc: ConfigurationError):
    logger.error("Configuración inválida: %s", str(exc))
    return JSONResponse(status_code=503, content={"detail": "Configuración de la API incompleta o inválida."})


@app.get("/", tags=["Estado"], include_in_schema=False)
@app.get("/health", tags=["Estado"])
def health():
    return {"status": "ok"}


@app.get("/ready", tags=["Estado"], responses={503: {"description": "BD o esquema no disponibles"}})
def ready(repository: RecommendationRepository = Depends(get_repository)):
    repository.ready()
    return {"status": "ready"}


@app.get(
    "/recommendations/{advertiser_id}/{model}",
    response_model=RecommendationsResponse,
    tags=["Recomendaciones"],
    responses={404: {"description": "Sin recomendaciones para advertiser/modelo/fecha"}, 503: {"description": "BD no disponible"}},
)
def recommendations(
    advertiser_id: str = Path(min_length=1, max_length=200),
    model: str = Depends(canonical_model),
    as_of: date | None = Depends(requested_date),
    settings: Settings = Depends(get_settings),
    repository: RecommendationRepository = Depends(get_repository),
):
    day = resolve_date(as_of, settings, repository, advertiser_id)
    rows = repository.read_range(day, day, advertiser_id=advertiser_id, model=model)
    result = recommendations_response(advertiser_id, model, day, rows)
    if not result["recommendations"]:
        raise HTTPException(status_code=404, detail="No hay recomendaciones para ese advertiser, modelo y fecha.")
    return result


@app.get("/history/{advertiser_id}/", response_model=HistoryResponse, tags=["Historial"])
def history(
    advertiser_id: str = Path(min_length=1, max_length=200),
    as_of: date | None = Depends(requested_date),
    settings: Settings = Depends(get_settings),
    repository: RecommendationRepository = Depends(get_repository),
):
    day = resolve_date(as_of, settings, repository, advertiser_id)
    if day < date(1, 1, 7):
        raise HTTPException(status_code=422, detail="La fecha del historial debe ser posterior a 0001-01-06.")
    rows = repository.read_range(day - timedelta(days=6), day, advertiser_id=advertiser_id)
    return history_response(advertiser_id, day, rows)


@app.get("/stats/", response_model=StatsResponse, tags=["Estadísticas"])
def stats(
    as_of: date | None = Depends(requested_date),
    settings: Settings = Depends(get_settings),
    repository: RecommendationRepository = Depends(get_repository),
):
    day = resolve_date(as_of, settings, repository)
    return stats_response(day, repository.read_range(day, day))
