"""Effective headroom: the lowest headroom on the path from a substation up to its GSP.

A primary substation can show spare capacity while its bulk supply point (BSP) or grid
supply point (GSP) is full. Each operator publishes its substations' parent BSP and GSP,
so parents are looked up by name within the same operator and the smallest headroom is
taken. Unmatched parents are reported rather than guessed.
"""
import pandas as pd

TRANSMISSION = {"nget", "national grid", "transmission"}  # parent names meaning "top of the network"


def _key(operator, name):
    """Normalised lookup key for a site within one operator (None for blanks and transmission)."""
    if name is None or name != name or str(name).strip().lower() in TRANSMISSION:
        return None
    return operator, str(name).strip().lower()


def add_effective_headroom(df):
    """Return a copy of df with effective_headroom_mw, limiting_level and parents_missing.

    effective_headroom_mw  min of the site's own headroom and its matched BSP and GSP headroom
    limiting_level         where that minimum comes from: local, BSP or GSP
    parents_missing        number of named parents (BSP, GSP) that are not sites in the operator's data
                           (a parent that is listed but has no headroom figure is not counted)
    """
    out = df.copy()
    known, headroom = set(), {}
    for op, name, hr in zip(out.operator, out.site_name, out.demand_headroom_mw):
        k = _key(op, name)
        if k:
            known.add(k)
            if pd.notna(hr):
                headroom.setdefault(k, hr)

    effective, level, missing = [], [], []
    for r in out.itertuples(index=False):
        options = [(r.demand_headroom_mw, "local")] if pd.notna(r.demand_headroom_mw) else []
        n_missing = 0
        for parent, lvl in ((r.parent_bsp, "BSP"), (r.parent_gsp, "GSP")):
            k = _key(r.operator, parent)
            if k is None or k == _key(r.operator, r.site_name):
                continue
            if k in headroom:
                options.append((headroom[k], lvl))
            elif k not in known:
                n_missing += 1
        best = min(options, key=lambda o: o[0]) if options else (None, None)
        effective.append(best[0])
        level.append(best[1])
        missing.append(n_missing)

    out["effective_headroom_mw"] = pd.to_numeric(pd.Series(effective, index=out.index), errors="coerce")
    out["limiting_level"] = level
    out["parents_missing"] = missing
    return out
