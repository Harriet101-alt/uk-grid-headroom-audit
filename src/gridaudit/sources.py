"""Connectors: download each operator's published data and map it to the common schema.

Only Northern Powergrid's heat map is open without registration. UK Power Networks
and NGED publish equivalent data behind a free account; their connectors run only
when an API key is set (UKPN_API_KEY, NGED_API_KEY) and are skipped otherwise.
"""
import io
import os
from datetime import datetime, timezone

import pandas as pd
import requests

from .schema import COLUMNS, normalise_rag, normalise_voltage, to_float

TIMEOUT = 120
HEADERS = {"User-Agent": "uk-grid-headroom-audit/0.1 (open-data research)"}


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ods_modified(host, dataset, key=None):
    url = f"https://{host}/api/explore/v2.1/catalog/datasets/{dataset}"
    params = {"apikey": key} if key else None
    meta = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT).json()
    return meta.get("metas", {}).get("default", {}).get("modified"), \
        meta.get("metas", {}).get("default", {}).get("license")


# --- Northern Powergrid (open) ------------------------------------------------
NPG_HOST = "northernpowergrid.opendatasoft.com"
NPG_DATASET = "heatmapdatatable"


def npg_records(raw, modified, licence, retrieved):
    """Map Northern Powergrid heat-map rows to the common schema."""
    rows = []
    for r in raw:
        loc = r.get("substation_location") or {}
        up = str(r.get("updemconst") or "").strip()
        rows.append({
            "operator": "Northern Powergrid",
            "site_name": r.get("psp_name"),
            "site_type": r.get("typetable"),
            "voltage_raw": r.get("pvoltage"),
            "voltage_kv": normalise_voltage(r.get("pvoltage")),
            "lat": to_float(loc.get("lat")),
            "lon": to_float(loc.get("lon")),
            "firm_capacity_mw": to_float(r.get("firm_cap")),
            "max_demand_mw": to_float(r.get("maxdemand")),
            "accepted_demand_mw": to_float(r.get("demtot")),
            "demand_headroom_mw": to_float(r.get("demhr")),
            "rag": normalise_rag(r.get("worst_case_constraint_dem_colour")),
            "upstream_constraint": None if up.lower() in ("", "no") else up,
            "source_dataset": f"{NPG_HOST}/{NPG_DATASET}",
            "source_url": f"https://{NPG_HOST}/explore/dataset/{NPG_DATASET}/",
            "licence": licence,
            "source_modified": modified,
            "retrieved_at": retrieved,
        })
    return rows


def fetch_npg():
    url = f"https://{NPG_HOST}/api/explore/v2.1/catalog/datasets/{NPG_DATASET}/exports/json"
    raw = requests.get(url, headers=HEADERS, timeout=TIMEOUT).json()
    modified, licence = _ods_modified(NPG_HOST, NPG_DATASET)
    return npg_records(raw, modified, licence, _now())


# --- UK Power Networks (free API key) -----------------------------------------
UKPN_HOST = "ukpowernetworks.opendatasoft.com"
UKPN_DATASET = "ukpn-capacity-heatmap"


def ukpn_records(df, modified, licence, retrieved):
    rows = []
    for r in df.to_dict("records"):
        rows.append({
            "operator": "UK Power Networks",
            "site_name": r.get("name"),
            "site_type": r.get("type"),
            "voltage_raw": r.get("voltages"),
            "voltage_kv": normalise_voltage(r.get("voltages")),
            "lat": to_float(r.get("latitude")),
            "lon": to_float(r.get("longitude")),
            "firm_capacity_mw": to_float(r.get("demandfirmcapacity")),
            "max_demand_mw": to_float(r.get("demandmaximum")),
            "accepted_demand_mw": to_float(r.get("loadconnectionoffersacceptedcapacity")),
            "demand_headroom_mw": to_float(r.get("demandavailablecapacity")),
            "rag": normalise_rag(r.get("demandconstraint")),
            "upstream_constraint": r.get("demandconstraintlimitingfactor") or None,
            "source_dataset": f"{UKPN_HOST}/{UKPN_DATASET}",
            "source_url": f"https://{UKPN_HOST}/explore/dataset/{UKPN_DATASET}/",
            "licence": licence,
            "source_modified": modified,
            "retrieved_at": retrieved,
        })
    return rows


def fetch_ukpn(key):
    url = f"https://{UKPN_HOST}/api/explore/v2.1/catalog/datasets/{UKPN_DATASET}/exports/csv"
    resp = requests.get(url, params={"apikey": key, "delimiter": ","},
                        headers=HEADERS, timeout=TIMEOUT)
    resp.raise_for_status()
    df = pd.read_csv(io.StringIO(resp.content.decode("utf-8-sig")))
    modified, licence = _ods_modified(UKPN_HOST, UKPN_DATASET, key)
    return ukpn_records(df, modified, licence, _now())


def fetch_all(log=print):
    """Run every available connector; report skipped ones instead of failing."""
    rows, status = [], {}
    connectors = [("Northern Powergrid", fetch_npg, None)]
    connectors.append(("UK Power Networks", fetch_ukpn, os.environ.get("UKPN_API_KEY")))
    for name, fn, key in connectors:
        if fn is not fetch_npg and not key:
            status[name] = "skipped (set UKPN_API_KEY; free registration)"
            continue
        try:
            got = fn(key) if key else fn()
            rows += got
            status[name] = f"ok ({len(got)} rows)"
        except Exception as exc:  # report and continue with the other sources
            status[name] = f"failed: {exc}"
    status["NGED"] = "not yet implemented (data requires a registered account)"
    status["SSEN"] = "not yet implemented (data API did not respond reliably)"
    for k, v in status.items():
        log(f"  {k}: {v}")
    return pd.DataFrame(rows, columns=COLUMNS), status
