-- Shared contract between pipeline (writes) and API (reads).
-- Run once against RDS:  psql -h <rds-host> -U <user> -d <db> -f db/schema.sql

CREATE TABLE IF NOT EXISTS recommendations (
    date          DATE             NOT NULL,
    advertiser_id TEXT             NOT NULL,
    model         TEXT             NOT NULL CHECK (model IN ('top_ctr', 'top_product')),
    rank          SMALLINT         NOT NULL CHECK (rank BETWEEN 1 AND 20),
    product_id    TEXT             NOT NULL,
    score         DOUBLE PRECISION,           -- CTR or view count
    PRIMARY KEY (date, advertiser_id, model, rank)
);

CREATE INDEX IF NOT EXISTS idx_reco_adv_date ON recommendations (advertiser_id, date);
