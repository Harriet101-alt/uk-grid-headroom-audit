"""Unit tests: every check fires on a minimal bad row and stays quiet on a clean one."""
import pandas as pd
import pytest

from gridaudit.checks import CHECKS, run_checks
from gridaudit.schema import COLUMNS, parse_constraint, parse_rag, parse_voltage, to_float
from gridaudit.sources import CONNECTORS, to_rows

TODAY = pd.Timestamp("2026-11-29", tz="UTC")
CLEAN = dict(operator="Test", site_name="S", lat=54.0, lon=-1.5, voltage_raw="33", voltage_kv=33.0,
             firm_capacity_mw=100.0, max_demand_mw=60.0, accepted_demand_mw=10.0,
             demand_headroom_mw=30.0, rag="Green", source_modified="2026-07-27T00:00:00+00:00")


def check(**changes):
    """Run all checks on one clean row with `changes` applied."""
    row = {c: None for c in COLUMNS} | CLEAN | changes
    return run_checks(pd.DataFrame([row], columns=COLUMNS), today=TODAY).iloc[0]


def test_clean_row_has_no_flags():
    assert check().flag_count == 0


@pytest.mark.parametrize("changes,flag", [
    ({"demand_headroom_mw": None}, "missing_headroom"),
    ({"lat": None}, "missing_location"),
    ({"lat": 40.0}, "missing_location"),
    ({"demand_headroom_mw": 5.0}, "headroom_identity"),
    ({"demand_headroom_mw": -2.0, "max_demand_mw": 92.0}, "negative_headroom"),
    ({"rag": "Red"}, "rag_red_with_headroom"),
    ({"demand_headroom_mw": 0.0, "upstream_constraint": "GSP Constraint"}, "rag_green_without_headroom"),
    ({"demand_headroom_mw": 0.0, "upstream_constraint": "GSP Constraint"}, "headroom_zeroed_upstream"),
    ({"upstream_constraint": "GSP Constraint"}, "upstream_constraint"),
    ({"demand_headroom_mw": 0.0, "max_demand_mw": 95.0, "rag": "Red"}, "headroom_floored"),
    ({"voltage_raw": "unknown", "voltage_kv": None}, "voltage_unparsed"),
    ({"source_modified": "2024-01-01T00:00:00+00:00"}, "stale_source"),
    ({"source_modified": None}, "stale_source"),
])
def test_each_check_fires(changes, flag):
    assert check(**changes)[f"flag_{flag}"]


def test_every_check_is_tested():
    tested = {f for _, f in test_each_check_fires.pytestmark[0].args[1]}
    assert tested == set(CHECKS)


def test_zeroed_upstream_is_not_counted_as_identity_mismatch():
    assert not check(demand_headroom_mw=0.0, upstream_constraint="GSP Constraint").flag_headroom_identity


def test_constraint_text_is_kept_in_output():
    assert check(upstream_constraint="GSP Constraint").upstream_constraint == "GSP Constraint"


@pytest.mark.parametrize("label,kv", [("132-33", 132), ("132 / 33", 132), ("33.0kV", 33), (11.0, 11), (None, None), ("n/a", None)])
def test_parse_voltage(label, kv):
    assert parse_voltage(label) == kv


def test_parsers():
    assert parse_rag(" R ") == "Red" and parse_rag("green") == "Green" and parse_rag("?") is None
    assert parse_constraint("NO") is None and parse_constraint("GSP Constraint") == "GSP Constraint"
    assert to_float("") is None and to_float("3.5") == 3.5 and to_float(float("nan")) is None


def test_northern_powergrid_mapping():
    raw = [{"psp_name": "A", "typetable": "Primary", "pvoltage": 11.0, "firm_cap": 23, "maxdemand": 8,
            "demtot": 1, "demhr": 14, "worst_case_constraint_dem_colour": "Green", "updemconst": "NO",
            "substation_location": {"lat": 53.8, "lon": -1.6}}]
    row = to_rows(CONNECTORS[0], raw, {"modified": "2026-07-27"}, "now")[0]
    assert list(row) == COLUMNS
    assert row["upstream_constraint"] is None and row["rag"] == "Green" and row["demand_headroom_mw"] == 14
