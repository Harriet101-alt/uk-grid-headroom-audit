import pandas as pd
import pytest

from gridaudit.checks import CHECKS, run_checks
from gridaudit.schema import COLUMNS, normalise_rag, normalise_voltage, to_float
from gridaudit.sources import npg_records

TODAY = pd.Timestamp("2026-11-29", tz="UTC")


def row(**kw):
    base = {c: None for c in COLUMNS}
    base.update(operator="Test", site_name="S", lat=54.0, lon=-1.5, voltage_raw="33",
                voltage_kv=33.0, firm_capacity_mw=100.0, max_demand_mw=60.0,
                accepted_demand_mw=10.0, demand_headroom_mw=30.0, rag="Green",
                source_modified="2026-07-27T00:00:00+00:00")
    base.update(kw)
    return base


def check(**kw):
    return run_checks(pd.DataFrame([row(**kw)], columns=COLUMNS), today=TODAY).iloc[0]


def test_clean_row_has_no_flags():
    assert check()["flag_count"] == 0


@pytest.mark.parametrize("kw,flag", [
    ({"demand_headroom_mw": None}, "missing_headroom"),
    ({"lat": None}, "missing_location"),
    ({"lat": 40.0}, "missing_location"),
    ({"demand_headroom_mw": 5.0}, "headroom_identity"),
    ({"demand_headroom_mw": -2.0, "max_demand_mw": 92.0}, "negative_headroom"),
    ({"rag": "Red"}, "rag_red_with_headroom"),
    ({"demand_headroom_mw": 0.0, "upstream_constraint": "GSP Constraint"}, "rag_green_without_headroom"),
    ({"demand_headroom_mw": 0.0, "upstream_constraint": "GSP Constraint"}, "headroom_zeroed_upstream"),
    ({"demand_headroom_mw": 0.0, "max_demand_mw": 95.0, "rag": "Red"}, "headroom_floored"),
    ({"voltage_raw": "unknown", "voltage_kv": None}, "voltage_unparsed"),
    ({"source_modified": "2024-01-01T00:00:00+00:00"}, "stale_source"),
    ({"source_modified": None}, "stale_source"),
])
def test_each_check_fires(kw, flag):
    assert check(**kw)[flag]


def test_zeroed_upstream_is_not_double_counted_as_identity():
    r = check(demand_headroom_mw=0.0, upstream_constraint="GSP Constraint")
    assert not r["headroom_identity"]


def test_every_check_is_described():
    out = run_checks(pd.DataFrame([row()], columns=COLUMNS), today=TODAY)
    assert set(CHECKS) <= set(out.columns)


@pytest.mark.parametrize("raw,kv", [("132-33", 132), ("132 / 33", 132), ("33.0kV", 33), (11.0, 11), (None, None), ("n/a", None)])
def test_normalise_voltage(raw, kv):
    assert normalise_voltage(raw) == kv


def test_normalise_rag_and_float():
    assert normalise_rag(" R ") == "Red" and normalise_rag("green") == "Green" and normalise_rag("?") is None
    assert to_float("") is None and to_float("3.5") == 3.5 and to_float(float("nan")) is None


def test_npg_mapping_treats_no_case_insensitively():
    raw = [{"psp_name": "A", "typetable": "Primary", "pvoltage": 11.0, "firm_cap": 23, "maxdemand": 8,
            "demtot": 1, "demhr": 14, "worst_case_constraint_dem_colour": "Green", "updemconst": "NO",
            "substation_location": {"lat": 53.8, "lon": -1.6}}]
    r = npg_records(raw, "2026-07-27", "licence", "now")[0]
    assert r["upstream_constraint"] is None and r["rag"] == "Green" and r["demand_headroom_mw"] == 14
