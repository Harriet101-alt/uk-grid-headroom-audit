"""Data-quality checks. Each check flags rows for review; nothing is corrected."""
from datetime import datetime, timezone

import pandas as pd

from .network import add_effective_headroom

TOLERANCE_MW = 1.0       # allowed rounding difference
RED_HEADROOM_MW = 20.0   # headroom that looks inconsistent with a Red rating
STALE_DAYS = 365
GB = {"lat": (49.8, 61.0), "lon": (-8.7, 2.0)}


def _expected(d):
    """Headroom implied by the operator's method: firm capacity - maximum demand,
    minus accepted demand where the operator's headroom is net of accepted connections."""
    net = d.headroom_net_of_accepted.fillna(False).astype(bool)
    return d.firm_capacity_mw - d.max_demand_mw - d.accepted_demand_mw.fillna(0).where(net, 0)


def _zeroed(d):
    return (d.demand_headroom_mw == 0) & (_expected(d) > TOLERANCE_MW) & d.upstream_constraint.notna()


def _floored(d):
    return (d.demand_headroom_mw == 0) & (_expected(d) < -TOLERANCE_MW)


def _stale(d, today):
    modified = pd.to_datetime(d.source_modified, utc=True, errors="coerce", format="ISO8601")
    return modified.isna() | ((today - modified).dt.days > STALE_DAYS)


# name -> (description, function(df, today) returning a boolean Series)
CHECKS = {
    "missing_headroom": ("No numeric demand headroom value",
                         lambda d, t: d.demand_headroom_mw.isna()),
    "missing_location": ("No coordinates, or coordinates outside Great Britain",
                         lambda d, t: ~(d.lat.between(*GB["lat"]) & d.lon.between(*GB["lon"]))),
    "headroom_zeroed_upstream": ("Published headroom is 0 although local capacity remains, with an upstream constraint recorded",
                                 lambda d, t: _zeroed(d)),
    "headroom_floored": ("Published headroom is 0 although demand plus accepted connections already exceed firm capacity",
                         lambda d, t: _floored(d)),
    "headroom_identity": ("Headroom differs by more than 1 MW from the figure implied by the operator's method (other cases)",
                          lambda d, t: ((d.demand_headroom_mw - _expected(d)).abs() > TOLERANCE_MW) & ~_zeroed(d) & ~_floored(d)),
    "negative_headroom": ("Published headroom is below zero",
                          lambda d, t: d.demand_headroom_mw < 0),
    "rag_red_with_headroom": ("Rated Red but shows more than 20 MW of headroom",
                              lambda d, t: (d.rag == "Red") & (d.demand_headroom_mw > RED_HEADROOM_MW)),
    "accepted_exceeds_headroom": ("Accepted demand connections exceed headroom that does not deduct them",
                                  lambda d, t: (d.headroom_net_of_accepted == False) & (d.accepted_demand_mw > d.demand_headroom_mw)),
    "rag_green_without_headroom": ("Rated Green but shows zero or negative headroom",
                                   lambda d, t: (d.rag == "Green") & (d.demand_headroom_mw <= 0)),
    "overstated_by_upstream": ("Published headroom is more than 1 MW above the effective headroom at its BSP or GSP",
                               lambda d, t: d.effective_headroom_mw < d.demand_headroom_mw - TOLERANCE_MW),
    "green_without_effective_headroom": ("Rated Green but its BSP or GSP has zero or negative headroom",
                                         lambda d, t: (d.rag == "Green") & (d.effective_headroom_mw <= 0) & (d.limiting_level != "local")),
    "parent_not_found": ("A named parent BSP or GSP is not in the operator's published data",
                         lambda d, t: d.parents_missing > 0),
    "upstream_constraint": ("Local rating may hide a constraint further up the network",
                            lambda d, t: d.upstream_constraint.notna()),
    "voltage_unparsed": ("Voltage label could not be read as a number",
                         lambda d, t: d.voltage_kv.isna() & d.voltage_raw.notna()),
    "stale_source": ("Source dataset not updated in the last 12 months, or no update date published",
                     _stale),
}

DESCRIPTIONS = {name: desc for name, (desc, _) in CHECKS.items()}


def run_checks(df, today=None):
    """Return df with effective headroom, a boolean `flag_<check>` column per check and a `flag_count`."""
    today = today or datetime.now(timezone.utc)
    numeric = ["lat", "lon", "voltage_kv", "firm_capacity_mw", "max_demand_mw",
               "accepted_demand_mw", "demand_headroom_mw"]
    df = add_effective_headroom(df.astype({c: float for c in numeric}))
    out = df.copy()
    for name, (_, test) in CHECKS.items():
        out[f"flag_{name}"] = test(df, today).fillna(False).astype(bool)
    out["flag_count"] = out[[f"flag_{n}" for n in CHECKS]].sum(axis=1)
    return out


def summarise(checked):
    """Return a table of flag counts by check (rows) and operator (columns)."""
    table = checked.groupby("operator")[[f"flag_{n}" for n in CHECKS]].sum().T
    table.index = [DESCRIPTIONS[i.removeprefix("flag_")] for i in table.index]
    table["Total"] = table.sum(axis=1)
    return table
