"""Connectors: download each operator's published data and map it to the common schema.

Each connector declares where its data lives and how its fields map to the schema.
Field paths may be nested with dots (e.g. "substation_location.lat"). Connectors with
a `key_env` run only when that API key is set.

`headroom_net_of_accepted` records each operator's method: whether published headroom
already deducts demand connections that have been accepted but not yet built.
"""
import io
import os
from datetime import datetime, timezone

import pandas as pd
import requests

from .schema import COLUMNS, parse_constraint, parse_name, parse_rag, parse_voltage, to_float

TIMEOUT = 120
HEADERS = {"User-Agent": "uk-grid-headroom-audit/0.1 (open-data research)"}
NUMERIC = ("firm_capacity_mw", "max_demand_mw", "accepted_demand_mw", "demand_headroom_mw")

# Fields shared by operators that publish the ENA "LTDS capacity heatmap" format.
LTDS_FIELDS = {"site_name": "name", "site_type": "type", "voltage_raw": "voltages",
               "firm_capacity_mw": "demandFirmCapacity", "max_demand_mw": "demandMaximum",
               "accepted_demand_mw": "loadConnectionOffersAcceptedCapacity",
               "demand_headroom_mw": "demandAvailableCapacity", "rag": "demandConstraint",
               "upstream_constraint": None, "lat": "latitude", "lon": "longitude",
               "parent_bsp": "BSP", "parent_gsp": "GSP"}

NGED_DATA = "https://connecteddata.nationalgrid.co.uk/dataset/efc70e7d-0d10-442d-b05b-8c715ca63980/resource"


def _enwl(level):
    """Connector for one of Electricity North West's heat maps ("pry" primary or "bsp")."""
    return {
        "operator": "Electricity North West",
        "portal": "ods", "host": "electricitynorthwest.opendatasoft.com", "dataset": f"enwl-{level}-heatmap",
        "key_env": "ENWL_API_KEY", "headroom_net_of_accepted": None,  # method not published in the data
        "fields": {"site_name": f"{level}_number", "site_type": "class", "voltage_raw": "voltage_kv",
                   "firm_capacity_mw": None, "max_demand_mw": None, "accepted_demand_mw": None,
                   "demand_headroom_mw": "demand_headroom_firm_mw", "rag": None,  # bands, not RAG
                   "upstream_constraint": None, "lat": "geo_point_2d.lat", "lon": "geo_point_2d.lon",
                   "parent_bsp": "bsp_number", "parent_gsp": "gsp_number"},
    }


def _spen(area, lat, lon):
    """Connector for an SP Energy Networks heat map: "spm" (Manweb) or "spd" (Distribution)."""
    fields = {k: (v.lower() if v else v) for k, v in LTDS_FIELDS.items()}
    return {
        "operator": "SP Energy Networks",
        "portal": "ods", "host": "spenergynetworks.opendatasoft.com",
        "dataset": f"distribution-capacity-heatmaps-{area}",
        "key_env": "SPEN_API_KEY", "headroom_net_of_accepted": None,  # not yet verified
        "fields": {**fields, "voltage_raw": "voltage", "lat": lat, "lon": lon},
    }


CONNECTORS = [
    {
        "operator": "Northern Powergrid",
        "portal": "ods", "host": "northernpowergrid.opendatasoft.com", "dataset": "heatmapdatatable",
        "headroom_net_of_accepted": True,
        "fields": {"site_name": "psp_name", "site_type": "typetable", "voltage_raw": "pvoltage",
                   "firm_capacity_mw": "firm_cap", "max_demand_mw": "maxdemand",
                   "accepted_demand_mw": "demtot", "demand_headroom_mw": "demhr",
                   "rag": "worst_case_constraint_dem_colour", "upstream_constraint": "updemconst",
                   "parent_bsp": "upstreamname", "parent_gsp": "gsp_name",
                   "lat": "substation_location.lat", "lon": "substation_location.lon"},
    },
    {
        "operator": "NGED",
        "portal": "ckan", "host": "connecteddata.nationalgrid.co.uk", "dataset": "ltds-capacity-heatmap",
        "urls": [f"{NGED_DATA}/{r}" for r in (
            "3d68b4be-162a-422a-8b97-ddec0c719dd2/download/east-midlands.json",
            "731fd088-5449-4809-84f5-d84790019218/download/west-midlands.json",
            "c9014c1e-de99-4fbd-96a1-5eac25501ea9/download/south-wales.json",
            "f48d8bbf-9780-4f8a-9d78-fcb0cb75e6ee/download/south-west.json")],
        "headroom_net_of_accepted": False,  # best fit; many sites match neither method
        "fields": LTDS_FIELDS,
    },
    {
        "operator": "SSEN",
        "portal": "ckan", "host": "data-api.ssen.co.uk", "dataset": "generation-availability-and-network-capacity",
        "resource_match": "Headroom Dashboard Data",  # newest monthly CSV is listed first
        "headroom_net_of_accepted": None, "unit": "MVA",
        "upstream_keyword": "Upstream",
        "fields": {"site_name": "Substation", "site_type": "Substation Type", "voltage_raw": "Voltage (kV)",
                   "firm_capacity_mw": None, "max_demand_mw": "Maximum Observed Gross Demand (MVA)",
                   "accepted_demand_mw": "Contracted Demand Excl BESS (MVA)",
                   "demand_headroom_mw": "Estimated Demand Headroom (MVA)",
                   "rag": "Substation Demand RAG Status", "upstream_constraint": "Demand Constraint",
                   "lat": "Location Latitude", "lon": "Location Longitude",
                   "parent_bsp": "Upstream BSP", "parent_gsp": "Upstream GSP"},
    },
    {
        "operator": "UK Power Networks",
        "portal": "ods", "host": "ukpowernetworks.opendatasoft.com", "dataset": "ukpn-capacity-heatmap",
        "key_env": "UKPN_API_KEY", "headroom_net_of_accepted": None,  # not yet verified
        "fields": {k: (v.lower() if v else v) for k, v in LTDS_FIELDS.items()},
    },
    _enwl("pry"),
    _enwl("bsp"),
    _spen("spm", "lat", "lon"),
    _spen("spd", "latitude", "longitude"),
]


def _get(record, path):
    """Return a value from a record by dotted path, or None if any part is missing."""
    for part in (path or "").split(".") if path else []:
        record = record.get(part) if isinstance(record, dict) else None
    return record if path else None


def to_rows(connector, records, meta, retrieved_at):
    """Map raw records from one connector to rows in the common schema."""
    f, rows = connector["fields"], []
    for r in records:
        row = {
            "operator": connector["operator"],
            "site_name": _get(r, f["site_name"]),
            "site_type": _get(r, f["site_type"]),
            "voltage_raw": _get(r, f["voltage_raw"]),
            "voltage_kv": parse_voltage(_get(r, f["voltage_raw"])),
            "parent_bsp": parse_name(_get(r, f.get("parent_bsp"))),
            "parent_gsp": parse_name(_get(r, f.get("parent_gsp"))),
            "lat": to_float(_get(r, f["lat"])),
            "lon": to_float(_get(r, f["lon"])),
            "rag": parse_rag(_get(r, f["rag"])),
            "upstream_constraint": parse_constraint(_get(r, f["upstream_constraint"]), connector.get("upstream_keyword")),
            "headroom_unit": connector.get("unit", "MW"),
            "headroom_net_of_accepted": connector.get("headroom_net_of_accepted"),
            "source_url": meta["url"],
            "licence": meta.get("license"),
            "source_modified": meta.get("modified"),
            "retrieved_at": retrieved_at,
            **{col: to_float(_get(r, f[col])) for col in NUMERIC},
        }
        rows.append({c: row[c] for c in COLUMNS})
    return rows


def _download(connector, api_key):
    """Return (records, metadata) for one connector from its portal."""
    get = lambda url, **p: requests.get(url, params={**p, **({"apikey": api_key} if api_key else {})},
                                        headers=HEADERS, timeout=TIMEOUT)
    host, dataset = connector["host"], connector["dataset"]
    if connector["portal"] == "ods":
        base = f"https://{host}/api/explore/v2.1/catalog/datasets/{dataset}"
        meta = get(base).json().get("metas", {}).get("default", {})
        if not meta:  # Opendatasoft hides restricted datasets instead of returning an error
            raise ValueError("dataset not visible; check the API key")
        return get(f"{base}/exports/json").json(), {
            "license": meta.get("license"), "modified": meta.get("modified"),
            "url": f"https://{host}/explore/dataset/{dataset}/"}
    pkg = get(f"https://{host}/api/3/action/package_show", id=dataset).json()["result"]
    if "resource_match" in connector:
        url = next(r["url"] for r in pkg["resources"]
                   if connector["resource_match"] in r["name"] and r.get("format") == "CSV")
        table = pd.read_csv(io.StringIO(get(url).content.decode("utf-8-sig")), low_memory=False)
        records = table.astype(object).where(table.notna(), None).to_dict("records")
    else:
        records = [r for url in connector["urls"] for r in get(url).json()]
    return records, {"license": pkg.get("license_title"), "modified": pkg.get("metadata_modified"),
                     "url": f"https://{host}/dataset/{dataset}"}


def fetch(connector, api_key=None):
    """Download one connector's dataset and return rows in the common schema."""
    records, meta = _download(connector, api_key)
    retrieved_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return to_rows(connector, records, meta, retrieved_at)


def fetch_all():
    """Run every available connector. Return (rows, status) without failing on one source."""
    rows, counts, status = [], {}, {}
    for c in CONNECTORS:
        op, key_env = c["operator"], c.get("key_env")
        key = os.environ.get(key_env) if key_env else None
        if key_env and not key:
            status[op] = f"skipped (set {key_env}; free registration)"
            continue
        try:
            got = fetch(c, key)
        except (requests.RequestException, ValueError, KeyError) as exc:
            status[op] = f"failed ({c['dataset']}): {exc}"
            continue
        rows += got
        counts[op] = counts.get(op, 0) + len(got)
        status[op] = f"ok ({counts[op]} rows)"
    return rows, status
