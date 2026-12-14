"""Same as GenerateTPData.ipynb (same seed -> same data), but writes .csv files
to data/local/raw/. Upload them to S3 with:

    aws s3 cp data/local/raw/ s3://<bucket>/raw/ --recursive
"""
import os
import random
import string

import pandas as pd

OUT = os.path.join(os.path.dirname(__file__), "local", "raw")
os.makedirs(OUT, exist_ok=True)

random.seed(4)
active_advertisers = [''.join(random.choices(string.ascii_uppercase + string.digits, k=20)) for _ in range(20)]
inactive_advertisers = [''.join(random.choices(string.ascii_uppercase + string.digits, k=20)) for _ in range(5)]
all_advertisers = active_advertisers + inactive_advertisers

pd.DataFrame(active_advertisers, columns=['advertiser_id']).to_csv(f'{OUT}/advertiser_ids.csv', index=False)

advertisers_catalogs = {}
for advertiser in all_advertisers:
    advertisers_catalogs[advertiser] = [''.join(random.choices(string.ascii_lowercase + string.digits, k=6)) for _ in range(100)]

possible_dates = [f'2026-11-{day:02d}' for day in range(15, 31)] + [f'2026-12-{day:02d}' for day in range(1, 20)]

product_views = [[advertiser := random.choice(all_advertisers), random.choice(advertisers_catalogs[advertiser]), random.choice(possible_dates)] for _ in range(100_000)]
df_product_views = pd.DataFrame(product_views, columns=['advertiser_id', 'product_id', 'date'])
df_product_views = df_product_views.sort_values('date').reset_index(drop=True)
df_product_views.to_csv(f'{OUT}/product_views.csv', index=False)

ads_views = [[advertiser := random.choice(all_advertisers), random.choice(advertisers_catalogs[advertiser]), random.choices(['impression', 'click'], weights=[99, 1])[0], random.choice(possible_dates)] for _ in range(100_000)]
df_ads_views = pd.DataFrame(ads_views, columns=['advertiser_id', 'product_id', 'type', 'date'])
df_ads_views = df_ads_views.sort_values('date').reset_index(drop=True)
df_ads_views.to_csv(f'{OUT}/ads_views.csv', index=False)

print(f"Wrote raw data to {OUT}")
