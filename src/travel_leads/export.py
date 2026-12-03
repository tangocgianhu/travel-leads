import datetime as dt
from pathlib import Path

import pandas as pd

from .email_scraper import is_platform_url

COLUMNS = [
    "name", "segments", "online_presence", "emails", "phone", "website",
    "maps_url", "primary_type", "rating", "reviews", "price_level", "address",
    "lat", "lng", "place_id",
]


def online_presence(website):
    if not website:
        return "none"
    if is_platform_url(website):
        return "platform only (OTA / social)"
    return "own website"


def build_table(leads, details=None, emails=None):
    details = details or {}
    emails = emails or {}
    rows = []
    for p in leads:
        d = details.get(p["place_id"], {})
        e = emails.get(p["place_id"], {})
        rows.append({
            **p,
            "phone": d.get("phone", ""),
            "website": d.get("website", ""),
            "maps_url": d.get("maps_url", ""),
            "emails": ", ".join(e.get("emails", [])),
            "online_presence": online_presence(d.get("website", "")) if d else "",
        })
    df = pd.DataFrame(rows)
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = None
    df["price_level"] = pd.to_numeric(df["price_level"], errors="coerce").astype("Int64")
    df["reviews"] = pd.to_numeric(df["reviews"], errors="coerce").fillna(0).astype(int)
    return df[COLUMNS].sort_values(["reviews", "rating"], ascending=False, na_position="last")


def write_csv(df, out_dir, prefix):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    path = out_dir / f"{prefix}_{stamp}.csv"
    # utf-8-sig so Excel opens Vietnamese text correctly
    df.to_csv(path, index=False, encoding="utf-8-sig")
    return path
