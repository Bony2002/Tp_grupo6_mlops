# TP Final MLOps — AdTech recommendations

Nightly Airflow pipeline (EC2) → Postgres (RDS) → FastAPI (ECS Express Mode).

```
S3 raw logs ──► FiltrarDatos ──► TopCTR ─────┐
                     │                       ├──► DBWriting ──► RDS Postgres ──► API
                     └─────────► TopProduct ─┘
```

## Live services (group 6)

- API: https://gr-21a60ed503cd45d0bc8de86d2e4403ed.ecs.us-east-2.on.aws/docs
  (e.g. `/recommendations/2WPF1NXECF3G6NUMWDO7/top_ctr`, `/history/2WPF1NXECF3G6NUMWDO7/`, `/stats/`)
- Airflow: `http://<EC2 public DNS>:8080` (the DNS changes each time the instance is started; credentials sent privately)

## Repo layout & owners

| Folder      | What                                              | Owner |
|-------------|---------------------------------------------------|-------|
| `db/`       | `schema.sql` (recommendations table)              | TBD   |
| `pipeline/` | Airflow DAG + task logic (`dags/adtech/`)         | TBD   |
| `api/`      | FastAPI app + Dockerfile + tests (see `api/README.md`) | TBD   |
| `data/`     | Script that generates the raw CSVs (from the class notebook) | TBD |
| `infra/`    | Setup notes for EC2 / RDS / S3 / ECS              | TBD   |

## Contracts (agree before changing!)

Everything below is shared between parts. If you change one, tell the group.

### 1. Database — `db/schema.sql`

Table `recommendations(date, advertiser_id, model, rank, product_id, score)`,
one row per recommended product. `model` is `'top_ctr'` or `'top_product'`.
The pipeline writes it, the API only reads it.

### 2. Files on S3 (or local disk) — `DATA_ROOT`

`DATA_ROOT` is either `s3://<bucket>` or a local folder like `./data/local`.
pandas handles both (needs `s3fs` for S3).

| Path                                         | Written by   | Columns |
|----------------------------------------------|--------------|---------|
| `raw/advertiser_ids.csv`                     | upload once  | advertiser_id |
| `raw/product_views.csv`                      | upload once  | advertiser_id, product_id, date |
| `raw/ads_views.csv`                          | upload once  | advertiser_id, product_id, type, date |
| `filtered/{ds}/product_views.csv`            | FiltrarDatos | same as raw |
| `filtered/{ds}/ads_views.csv`                | FiltrarDatos | same as raw |
| `models/{ds}/top_ctr.csv`                    | TopCTR       | advertiser_id, product_id, score, rank |
| `models/{ds}/top_product.csv`                | TopProduct   | advertiser_id, product_id, score, rank |

`{ds}` is the run date (`YYYY-MM-DD`). `rank` starts at 1, max 20 per advertiser.

### 3. Environment variables — `.env.example`

`PG_HOST, PG_PORT, PG_DB, PG_USER, PG_PASSWORD` (pipeline + API),
`PG_SSLMODE, API_DATE_POLICY, APP_TIMEZONE` (API only), `DATA_ROOT` (pipeline).
Copy to `.env` and fill in. **Never commit `.env`.**

### 4. API endpoints

| Route | Returns |
|-------|---------|
| `/recommendations/<ADV>/<model>` | top 20 of `top_ctr` or `top_product` (also `TopCTR` / `TopProduct`) |
| `/history/<ADV>/` | both models for the last 7 days |
| `/stats/` | advertisers and rows per model, and products shared by both models per advertiser |
| `/health`, `/ready` | API up / API can reach the database |

With `API_DATE_POLICY=latest` "today" is the latest day loaded (D16). The three data routes
accept `?as_of=YYYY-MM-DD` to ask for a specific day. Details in `api/README.md`.

## Local development (no AWS needed)

```bash
# 1. raw data
pip install pandas
python data/generate_data.py            # writes data/local/raw/*.csv

# 2. Postgres + API (needs Docker)
docker compose up --build               # db on :5432 (schema auto-loaded), api on :8000
open http://localhost:8000/docs

# 3. pipeline tasks without Airflow (needs the PG_* vars from .env; --no-db skips the DB write)
cd pipeline && pip install -r requirements.txt
DATA_ROOT=../data/local python run_local.py 2026-12-01
# repeat for 7 consecutive days to fill /history/

# 4. API tests (no database needed)
cd api && pip install -r requirements-dev.txt && pytest
```

## Decisions & problems log

Every decision made because the enunciado is open-ended, and every tooling problem we hit
(with its fix), goes in [`DECISIONES_Y_PROBLEMAS.md`](DECISIONES_Y_PROBLEMAS.md).
It's the raw material for the report — add to it as you work.

## Decisions still open (summary)

- [x] Models use **only the day's logs** (`date == ds`). With ~1% clicks a day gives
      ~1 product with CTR > 0 per advertiser; TopCTR breaks ties by impressions, then
      product_id. Revisit if we want a rolling window / smoothing.
- [ ] Airflow 3 `@daily`: the run triggered at 00:00 on day X has `ds = X` (not X-1 as in
      Airflow 2). Fine with this synthetic data (all dates exist); mention in the report.
- [x] `/stats/` contents: counts per model and products shared by both models (D20).
- [x] Model names accepted in the URL: both `top_ctr` and `TopCTR`, case-insensitive (D3).

## Deadlines

- Repo + report: **Mon Dec 14, 23:59** (campus, "TP Final", one per group)
- Services up for grading: **Thu Dec 17** — turn RDS/EC2/ECS off in between.
