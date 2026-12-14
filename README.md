# TP Final MLOps — Recomendaciones para AdTech (Grupo 6)

Un pipeline nocturno en Airflow calcula dos modelos de recomendación por advertiser, los guarda en PostgreSQL
y una API los sirve.

```
S3 (raw/) ──► FiltrarDatos ──► TopCTR ─────┐
                   │                       ├──► DBWriting ──► RDS PostgreSQL ──► API
                   └─────────► TopProduct ─┘
```

## Servicios en AWS

- **API:** https://gr-21a60ed503cd45d0bc8de86d2e4403ed.ecs.us-east-2.on.aws/docs
  (por ejemplo `/recommendations/2WPF1NXECF3G6NUMWDO7/top_ctr`, `/history/2WPF1NXECF3G6NUMWDO7/`, `/stats/`)
- **Airflow:** `http://<DNS público de la EC2>:8080`. El DNS cambia cada vez que se enciende la instancia;
  la dirección y el usuario se pasan por privado el día de la corrección.

## Dónde está cada cosa

| Archivo / carpeta | Qué hay |
|---|---|
| [`INFORME.md`](INFORME.md) | El informe: arquitectura, pasos principales, dificultades y limitaciones |
| [`DECISIONES_Y_PROBLEMAS.md`](DECISIONES_Y_PROBLEMAS.md) | Cada decisión (D#) y cada problema (P#), en detalle |
| [`infra/README.md`](infra/README.md) | Cómo se armó AWS, qué hacer el día de la corrección y qué apagar después |
| `db/` | `schema.sql` (la tabla) e `init_db.py` (crea las bases y la tabla) |
| `pipeline/` | El DAG de Airflow y sus tareas (`dags/adtech/`); `run_local.py` corre un día sin Airflow |
| `api/` | La API (FastAPI), su Dockerfile y tests. Ver [`api/README.md`](api/README.md) y [`api/DEPLOY_AWS.md`](api/DEPLOY_AWS.md) |
| `data/` | Script que genera los CSV crudos (los mismos que el notebook de la cátedra) |

## Contratos entre las partes

Las partes solo se comunican por estas tres cosas. Si se cambia alguna, hay que avisar al grupo.

**1. La tabla** (`db/schema.sql`): `recommendations(date, advertiser_id, model, rank, product_id, score)`, una fila
por producto recomendado. `model` es `top_ctr` o `top_product`. El pipeline escribe y la API solo lee.

**2. Los archivos** en `DATA_ROOT`, que puede ser un bucket (`s3://grupo-6-2026-adtech`) o una carpeta local
(`./data/local`):

| Ruta | La escribe | Columnas |
|---|---|---|
| `raw/advertiser_ids.csv` | se sube una vez | advertiser_id |
| `raw/product_views.csv` | se sube una vez | advertiser_id, product_id, date |
| `raw/ads_views.csv` | se sube una vez | advertiser_id, product_id, type, date |
| `filtered/{fecha}/product_views.csv`, `filtered/{fecha}/ads_views.csv` | FiltrarDatos | las mismas que raw |
| `models/{fecha}/top_ctr.csv`, `models/{fecha}/top_product.csv` | TopCTR, TopProduct | advertiser_id, product_id, score, rank |

`{fecha}` es el día de la corrida (`AAAA-MM-DD`). `rank` va de 1 a 20 por advertiser.

**3. Las variables de entorno** (ver `.env.example`): `PG_HOST`, `PG_PORT`, `PG_DB`, `PG_USER`, `PG_PASSWORD`
(pipeline y API), `DATA_ROOT` (pipeline) y `PG_SSLMODE`, `API_DATE_POLICY`, `APP_TIMEZONE` (API).
Se copia a `.env` y se completa. **`.env` nunca se sube al repo.**

## Rutas de la API

| Ruta | Devuelve |
|---|---|
| `/recommendations/<ADV>/<modelo>` | El top 20 de `top_ctr` o `top_product` (también acepta `TopCTR` / `TopProduct`) |
| `/history/<ADV>/` | Los dos modelos de los últimos 7 días |
| `/stats/` | Advertisers y filas por modelo, y cuántos productos comparten los dos modelos en cada advertiser |
| `/health`, `/ready` | La API está viva / la API llega a la base |

"Hoy" es el último día cargado (D21). Las tres rutas de datos aceptan `?as_of=AAAA-MM-DD` para pedir otro día.

## Probarlo en local (sin AWS)

```bash
# 1. Datos crudos
pip install pandas
python data/generate_data.py            # escribe data/local/raw/*.csv

# 2. Postgres + API (necesita Docker)
docker compose up --build               # base en :5432 con la tabla creada, API en http://localhost:8000/docs

# 3. Un día del pipeline sin Airflow (necesita las variables PG_* del .env; --no-db no escribe en la base)
cd pipeline && pip install -r requirements.txt
DATA_ROOT=../data/local python run_local.py 2026-12-01
# repetirlo para 7 días seguidos para que /history/ tenga datos

# 4. Tests de la API (no necesitan base)
cd api && pip install -r requirements-dev.txt && python -m pytest -q
```

## Fechas

- Entrega del repo y el informe: **lunes 14/12, 23:59** (campus, carpeta "TP Final", una por grupo).
- Servicios encendidos para la corrección: **jueves 17/12**. Los pasos de ese día y cómo apagar todo
  después están en [`infra/README.md`](infra/README.md).
