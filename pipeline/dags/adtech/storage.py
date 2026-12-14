"""Read/write CSVs under DATA_ROOT (s3://bucket or a local folder).
Paths follow the contract in the README."""
import os

import pandas as pd


def path(*parts):
    root = os.environ.get("DATA_ROOT", "./data/local").rstrip("/")
    return "/".join([root, *parts])


def read_csv(*parts):
    return pd.read_csv(path(*parts))


def write_csv(df, *parts):
    p = path(*parts)
    if not p.startswith("s3://"):
        os.makedirs(os.path.dirname(p), exist_ok=True)
    df.to_csv(p, index=False)
    return p
