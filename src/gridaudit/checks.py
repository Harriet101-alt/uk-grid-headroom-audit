"""Data-quality checks. Each check flags rows; nothing is silently corrected."""
from datetime import datetime, timezone

import pandas as pd

GB_BOUNDS = (49.8, 61.0, -8.7, 2.0)  # lat_min, lat_max, lon_min, lon_max
IDENTITY_TOLERANCE_MW = 1.0
RAG_HEADROOM_MW = 20.0
STALE_DAYS = 365

CHECKS = {
    "missing_headroom": "No numeric demand headroom value",
    "missing_location": "No coordinates, or coordinates outside Great Britain",
    "headroom_zeroed_upstream": "Published headroom is 0 although local capacity remains, with an upstream constraint recorded",
    "headroom_floored": "Published headroom is 0 although demand plus accepted connections already exceed firm capacity",
    "headroom_identity": "Headroom differs from firm capacity - max demand - accepted demand by more than 1 MW (other cases)",
    "negative_headroom": "Published headroom is below zero",
    "rag_red_with_headroom": "Rated Red but shows more than 20 MW of headroom",
    "rag_green_without_headroom": "Rated Green but shows zero or negative headroom",
    "upstream_constraint": "Local rating may hide a constraint further up the network",
    "voltage_unparsed": "Voltage label could not be read as a number",
    "stale_source": "Source dataset not updated in the last 12 months, or no update date published",
}


def run_checks(df, today=None):
    """Return a copy of df with one boolean column per check plus a flag count."""
    today = today or datetime.now(timezone.utc)
    out = df.copy()
    hr, firm = out["demand_headroom_mw"], out["firm_capacity_mw"]
    md, acc = out["max_demand_mw"], out["accepted_demand_mw"]
    lat, lon = out["lat"], out["lon"]

    out["missing_headroom"] = hr.isna()
    inside = lat.between(GB_BOUNDS[0], GB_BOUNDS[1]) & lon.between(GB_BOUNDS[2], GB_BOUNDS[3])
    out["missing_location"] = ~inside.fillna(False).astype(bool)
    expected = firm - md - acc.fillna(0)
    mismatch = ((hr - expected).abs() > IDENTITY_TOLERANCE_MW).fillna(False)
    zeroed = (hr == 0) & (expected > IDENTITY_TOLERANCE_MW) & out["upstream_constraint"].notna()
    out["headroom_zeroed_upstream"] = zeroed.fillna(False)
    out["headroom_floored"] = ((hr == 0) & (expected < -IDENTITY_TOLERANCE_MW)).fillna(False)
    out["headroom_identity"] = mismatch & ~out["headroom_zeroed_upstream"] & ~out["headroom_floored"]
    out["negative_headroom"] = (hr < 0).fillna(False)
    out["rag_red_with_headroom"] = ((out["rag"] == "Red") & (hr > RAG_HEADROOM_MW)).fillna(False)
    out["rag_green_without_headroom"] = ((out["rag"] == "Green") & (hr <= 0)).fillna(False)
    out["upstream_constraint"] = out["upstream_constraint"].notna()
    out["voltage_unparsed"] = out["voltage_kv"].isna() & out["voltage_raw"].notna()
    modified = pd.to_datetime(out["source_modified"], utc=True, errors="coerce")
    out["stale_source"] = modified.isna() | ((today - modified).dt.days > STALE_DAYS)

    flags = list(CHECKS)
    out[flags] = out[flags].astype(bool)
    out["flag_count"] = out[flags].sum(axis=1)
    return out


def summarise(checked):
    """Counts per operator and check, for the report."""
    flags = list(CHECKS)
    table = checked.groupby("operator")[flags].sum().T
    table["Total"] = table.sum(axis=1)
    table.insert(0, "Check", [CHECKS[f] for f in table.index])
    return table
