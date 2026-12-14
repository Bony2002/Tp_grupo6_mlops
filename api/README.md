# API de recomendaciones (parte 2)

FastAPI + uvicorn. Lee las recomendaciones precomputadas que el pipeline escribe en PostgreSQL
(tabla `recommendations`, ver `db/schema.sql`). No calcula modelos, no escribe y no crea tablas.

Desplegada en ECS Express Mode: https://gr-21a60ed503cd45d0bc8de86d2e4403ed.ecs.us-east-2.on.aws/docs
(cómo se desplegó y cómo actualizarla: `DEPLOY_AWS.md`).

## Rutas

| Ruta | Resultado |
|---|---|
| `GET /recommendations/{advertiser_id}/{model}` | Top 20 del advertiser para ese modelo, ordenado por `rank`. |
| `GET /history/{advertiser_id}/` | Los dos modelos para los últimos 7 días (fecha−6 a fecha). |
| `GET /stats/` | Advertisers y filas por modelo, y coincidencia entre los dos modelos por advertiser. |
| `GET /health` (y `/`) | El proceso está vivo. No consulta la base: es el health check de ECS. |
| `GET /ready` | La API llega a la base y la tabla tiene las columnas esperadas. |

Modelos aceptados sin distinguir mayúsculas: `top_ctr`, `TopCTR`, `topctr`, `top_product`, `TopProduct`,
`topproduct`. La respuesta usa siempre `top_ctr` / `top_product`.

Las tres rutas de datos aceptan `?as_of=YYYY-MM-DD` para pedir un día puntual:

```bash
curl https://<url>/recommendations/2WPF1NXECF3G6NUMWDO7/TopCTR
curl 'https://<url>/history/2WPF1NXECF3G6NUMWDO7/?as_of=2026-12-17'
curl https://<url>/stats/
```

## Qué día devuelve (D16, D21)

Sin `as_of`, la fecha depende de `API_DATE_POLICY`:

- `latest` (la que usamos en ECS y en el `docker-compose.yml`): el último día cargado que no sea futuro,
  por advertiser en `/recommendations/` y `/history/`, global en `/stats/`. Si una corrida del pipeline
  falla, la API sigue respondiendo con el día anterior.
- `today`: el día de calendario según `APP_TIMEZONE`. Si el pipeline no corrió, devuelve 404.

La fecha usada siempre va en el JSON. El historial incluye solo los días que tienen filas.

## `/stats/` (D20)

Para el día elegido: cantidad de advertisers y de filas, total y por modelo, y para cada advertiser con los
dos modelos, cuántos productos tienen en común, la unión y Jaccard (en común / unión).

## Errores

- 404: no hay recomendaciones para ese advertiser, modelo y fecha.
- 422: modelo o fecha inválidos.
- 503: no se puede conectar a la base o la tabla no tiene las columnas esperadas. El mensaje es genérico,
  sin credenciales ni SQL.
- `/history/` vacío devuelve 200 con `days: []`; `/stats/` sin filas devuelve conteos en cero.

## Configuración

| Variable | Uso |
|---|---|
| `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASSWORD` | Conexión, mismos nombres que el pipeline. |
| `PG_SSLMODE` | `require` en RDS (y valor por defecto), `disable` para el Postgres local sin SSL. |
| `API_DATE_POLICY` | `latest` o `today`. El valor por defecto del código es `today`; en ECS y local usamos `latest`. |
| `APP_TIMEZONE` | Por defecto `America/Buenos_Aires`. |
| `DB_SCHEMA`, `DB_TABLE` | Por defecto `public`, `recommendations`. |
| `DB_CONNECT_TIMEOUT`, `DB_STATEMENT_TIMEOUT_MS` | Por defecto 5 s y 5000 ms. |

Cada consulta abre una conexión de solo lectura y la cierra al terminar (P8). Los valores van parametrizados.

## Correr en local

Con Docker, desde la raíz del repo: `docker compose up --build` (Postgres con el esquema + API en :8000).

Sin Docker, desde esta carpeta y con un Postgres accesible:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # completar
python -m uvicorn app.main:app --env-file .env --port 8000
```

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Dos tests necesitan un Postgres real y se saltean si no está `TEST_POSTGRES_DSN`. Crean un esquema aleatorio y
lo borran al terminar; usar una base descartable, nunca la RDS:

```bash
TEST_POSTGRES_DSN='host=localhost port=5432 dbname=adtech user=adtech password=adtech sslmode=disable' python -m pytest -q
```

## Archivos

`app/main.py` rutas · `app/repository.py` SQL · `app/db.py` conexiones · `app/config.py` variables de entorno ·
`app/service.py` arma las respuestas · `app/schemas.py` formato del JSON · `tests/` pruebas.
