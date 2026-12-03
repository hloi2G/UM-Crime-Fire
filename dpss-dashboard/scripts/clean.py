"""Step 1: read the raw log, decode text, parse dates and drop duplicate entries."""
import html
import pandas as pd

START = pd.Timestamp("2025-01-01")
TEXT = ["description", "location", "address", "disposition", "narrative"]


def clean(path):
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    stats = {"raw_rows": len(df)}
    for c in TEXT:
        df[c] = (df[c].fillna("").astype(str).map(html.unescape)
                 .str.replace(r"\s+", " ", regex=True).str.strip())
    df["narrative"] = df["narrative"].str.replace(" ' ", "'", regex=False)
    df["description"] = df["description"].str.upper()
    df["dt"] = pd.to_datetime(df["date"], format="%Y-%m-%d %H:%M:%S.%f", errors="coerce")
    bad = df.dt.isna()
    if bad.any():
        df.loc[bad, "dt"] = pd.to_datetime(df.loc[bad, "date"], errors="coerce")
    stats["bad_dates"] = int(df.dt.isna().sum())
    df = df[df.dt.notna()]
    stats["before_start"] = int((df.dt < START).sum())
    df = df[df.dt >= START]
    for c in ["latitude", "longitude"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    dups = df.narrative.str.contains(r"duplicate (?:cfs )?to", case=False, regex=True)
    stats["duplicates_removed"] = int(dups.sum())
    df = df[~dups].drop_duplicates("id").reset_index(drop=True)
    return df, stats
