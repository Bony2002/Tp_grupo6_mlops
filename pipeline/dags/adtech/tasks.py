"""Pipeline task logic. Plain functions of the run date `ds` (YYYY-MM-DD),
so they can be run and tested without Airflow (see run_local.py)."""
from adtech.db import replace_recommendations
from adtech.storage import read_csv, write_csv

TOP_N = 20
MODELS = ["top_ctr", "top_product"]


def top_n_per_advertiser(df, sort_cols):
    """Keep the best TOP_N rows per advertiser (sorted by sort_cols, descending)
    and add a 1-based rank column."""
    # stable sort -> remaining ties keep product_id order, so reruns give the same result
    df = df.sort_values(["advertiser_id"] + sort_cols, ascending=[True] + [False] * len(sort_cols), kind="stable")
    df = df.groupby("advertiser_id").head(TOP_N).copy()
    df["rank"] = df.groupby("advertiser_id").cumcount() + 1
    return df[["advertiser_id", "product_id", "score", "rank"]]


def filtrar_datos(ds):
    """raw/* -> filtered/{ds}/*: keep rows of day `ds` from active advertisers."""
    active = read_csv("raw", "advertiser_ids.csv")["advertiser_id"]
    product_views = read_csv("raw", "product_views.csv")
    ads_views = read_csv("raw", "ads_views.csv")

    product_views = product_views[(product_views["date"] == ds) & product_views["advertiser_id"].isin(active)]
    ads_views = ads_views[(ads_views["date"] == ds) & ads_views["advertiser_id"].isin(active)]

    write_csv(product_views, "filtered", ds, "product_views.csv")
    write_csv(ads_views, "filtered", ds, "ads_views.csv")
    print(f"{ds}: {len(product_views)} product views, {len(ads_views)} ad events")


def top_ctr(ds):
    """filtered/{ds}/ads_views.csv -> models/{ds}/top_ctr.csv
    Columns: advertiser_id, product_id, score (=CTR), rank (1..20).
    Ties (very common: ~1% clicks) are broken by number of impressions."""
    ads = read_csv("filtered", ds, "ads_views.csv")

    ads["clicks"] = (ads["type"] == "click").astype(int)
    ads["impressions"] = (ads["type"] == "impression").astype(int)
    stats = ads.groupby(["advertiser_id", "product_id"], as_index=False)[["clicks", "impressions"]].sum()

    # a click with no impression that day would give CTR = inf, so drop those
    stats = stats[stats["impressions"] > 0]
    stats["score"] = stats["clicks"] / stats["impressions"]

    result = top_n_per_advertiser(stats, ["score", "impressions"])
    write_csv(result, "models", ds, "top_ctr.csv")


def top_product(ds):
    """filtered/{ds}/product_views.csv -> models/{ds}/top_product.csv
    Columns: advertiser_id, product_id, score (=views), rank (1..20)."""
    views = read_csv("filtered", ds, "product_views.csv")

    counts = views.groupby(["advertiser_id", "product_id"], as_index=False).size()
    counts = counts.rename(columns={"size": "score"})

    result = top_n_per_advertiser(counts, ["score"])
    write_csv(result, "models", ds, "top_product.csv")


def db_writing(ds):
    """models/{ds}/*.csv -> recommendations table. Idempotent: re-running a day
    replaces that day's rows."""
    rows = []
    for model in MODELS:
        df = read_csv("models", ds, f"{model}.csv")
        rows += [(r.advertiser_id, model, int(r.rank), r.product_id, float(r.score))
                 for r in df.itertuples()]
    written = replace_recommendations(ds, rows)
    print(f"{ds}: wrote {written} rows")
