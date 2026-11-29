"""Connectors: download each operator's published data and map it to the common schema.

Each connector is a dict describing one Opendatasoft dataset and how its fields map
to the schema. Connectors with a `key_env` run only when that API key is set.
"""
import os
from datetime import datetime, timezone

import requests

from .schema import COLUMNS, parse_constraint, parse_rag, parse_voltage, to_float

TIMEOUT = 120
HEADERS = {"User-Agent": "uk-grid-headroom-audit/0.1 (open-data research)"}

CONNECTORS = [
    {
        "operator": "Northern Powergrid",
        "host": "northernpowergrid.opendatasoft.com",
        "dataset": "heatmapdatatable",
        "key_env": None,
        "fields": {"site_name": "psp_name", "site_type": "typetable", "voltage_raw": "pvoltage",
                   "firm_capacity_mw": "firm_cap", "max_demand_mw": "maxdemand",
                   "accepted_demand_mw": "demtot", "demand_headroom_mw": "demhr",
                   "rag": "worst_case_constraint_dem_colour", "upstream_constraint": "updemconst",
                   "location": "substation_location"},
    },
    {
        "operator": "UK Power Networks",
        "host": "ukpowernetworks.opendatasoft.com",
        "dataset": "ukpn-capacity-heatmap",
        "key_env": "UKPN_API_KEY",
        "fields": {"site_name": "name", "site_type": "type", "voltage_raw": "voltages",
                   "firm_capacity_mw": "demandfirmcapacity", "max_demand_mw": "demandmaximum",
                   "accepted_demand_mw": "loadconnectionoffersacceptedcapacity",
                   "demand_headroom_mw": "demandavailablecapacity", "rag": "demandconstraint",
                   "upstream_constraint": "demandconstraintlimitingfactor", "location": "geo_point_2d"},
    },
]

NOT_IMPLEMENTED = {
    "NGED": "not yet implemented (data requires a registered account)",
    "SSEN": "not yet implemented (data API did not respond reliably)",
}


def to_rows(connector, records, meta, retrieved_at):
    """Map raw records from one connector to rows in the common schema."""
    f = connector["fields"]
    rows = []
    for r in records:
        loc = r.get(f["location"]) or {}
        row = {
            "operator": connector["operator"],
            "site_name": r.get(f["site_name"]),
            "site_type": r.get(f["site_type"]),
            "voltage_raw": r.get(f["voltage_raw"]),
            "voltage_kv": parse_voltage(r.get(f["voltage_raw"])),
            "lat": to_float(loc.get("lat")),
            "lon": to_float(loc.get("lon")),
            "rag": parse_rag(r.get(f["rag"])),
            "upstream_constraint": parse_constraint(r.get(f["upstream_constraint"])),
            "source_url": f"https://{connector['host']}/explore/dataset/{connector['dataset']}/",
            "licence": meta.get("license"),
            "source_modified": meta.get("modified"),
            "retrieved_at": retrieved_at,
        }
        for col in ("firm_capacity_mw", "max_demand_mw", "accepted_demand_mw", "demand_headroom_mw"):
            row[col] = to_float(r.get(f[col]))
        rows.append({c: row[c] for c in COLUMNS})
    return rows


def fetch(connector, api_key=None):
    """Download one connector's dataset and its metadata; return schema rows."""
    base = f"https://{connector['host']}/api/explore/v2.1/catalog/datasets/{connector['dataset']}"
    params = {"apikey": api_key} if api_key else {}
    get = lambda url: requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
    records = get(f"{base}/exports/json").json()
    meta = get(base).json().get("metas", {}).get("default", {})
    retrieved_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return to_rows(connector, records, meta, retrieved_at)


def fetch_all():
    """Run every available connector. Return (rows, status) without failing on one source."""
    rows, status = [], {}
    for c in CONNECTORS:
        key = os.environ.get(c["key_env"]) if c["key_env"] else None
        if c["key_env"] and not key:
            status[c["operator"]] = f"skipped (set {c['key_env']}; free registration)"
            continue
        try:
            got = fetch(c, key)
            rows += got
            status[c["operator"]] = f"ok ({len(got)} rows)"
        except (requests.RequestException, ValueError) as exc:
            status[c["operator"]] = f"failed: {exc}"
    return rows, {**status, **NOT_IMPLEMENTED}
