"""Unit tests: every check fires on a minimal bad row and stays quiet on a clean one."""
import pandas as pd
import pytest

from gridaudit.checks import CHECKS, run_checks
from gridaudit.schema import COLUMNS, parse_constraint, parse_rag, parse_voltage, to_float
from gridaudit.sources import CONNECTORS, to_rows

TODAY = pd.Timestamp("2026-11-29", tz="UTC")
CLEAN = dict(operator="Test", site_name="S", lat=54.0, lon=-1.5, voltage_raw="33", voltage_kv=33.0,
             firm_capacity_mw=100.0, max_demand_mw=60.0, accepted_demand_mw=10.0,
             demand_headroom_mw=30.0, rag="Green", headroom_net_of_accepted=True, source_modified="2026-07-27T00:00:00+00:00")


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
    ({"headroom_net_of_accepted": False, "demand_headroom_mw": 5.0, "accepted_demand_mw": 35.0, "max_demand_mw": 60.0}, "accepted_exceeds_headroom"),
    ({"voltage_raw": "unknown", "voltage_kv": None}, "voltage_unparsed"),
    ({"source_modified": "2024-01-01T00:00:00+00:00"}, "stale_source"),
    ({"source_modified": None}, "stale_source"),
])
def test_each_check_fires(changes, flag):
    assert check(**changes)[f"flag_{flag}"]


NETWORK_CHECKS = {"overstated_by_upstream", "green_without_effective_headroom", "parent_not_found"}


def test_every_check_is_tested():
    tested = {f for _, f in test_each_check_fires.pytestmark[0].args[1]}
    assert tested | NETWORK_CHECKS == set(CHECKS)


def network(gsp_headroom=-3.0, bsp_name="B1"):
    """A primary (30 MW, Green) under BSP B1 (12 MW) under GSP G1."""
    rows = [CLEAN | {"site_name": "P1", "parent_bsp": bsp_name, "parent_gsp": "G1"},
            CLEAN | {"site_name": "B1", "demand_headroom_mw": 12.0, "max_demand_mw": 78.0, "parent_gsp": "G1"},
            CLEAN | {"site_name": "G1", "demand_headroom_mw": gsp_headroom, "max_demand_mw": 93.0, "rag": "Red"}]
    df = pd.DataFrame([{c: None for c in COLUMNS} | r for r in rows], columns=COLUMNS)
    return run_checks(df, today=TODAY).set_index("site_name")


def test_effective_headroom_takes_lowest_level():
    p = network().loc["P1"]
    assert p.effective_headroom_mw == -3.0 and p.limiting_level == "GSP"
    assert p.flag_overstated_by_upstream and p.flag_green_without_effective_headroom


def test_bsp_can_be_limiting():
    p = network(gsp_headroom=50.0).loc["P1"]
    assert p.effective_headroom_mw == 12.0 and p.limiting_level == "BSP"
    assert p.flag_overstated_by_upstream and not p.flag_green_without_effective_headroom


def test_local_limit_and_no_self_reference():
    g = network().loc["G1"]
    assert g.limiting_level == "local" and not g.flag_overstated_by_upstream and g.parents_missing == 0


def test_missing_parent_is_flagged_not_guessed():
    p = network(bsp_name="Unknown BSP").loc["P1"]
    assert p.flag_parent_not_found and p.limiting_level == "GSP"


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
    row = to_rows(CONNECTORS[0], raw, {"modified": "2026-07-27", "url": "u"}, "now")[0]
    assert list(row) == COLUMNS
    assert row["upstream_constraint"] is None and row["rag"] == "Green" and row["demand_headroom_mw"] == 14


def test_gross_method_does_not_deduct_accepted_demand():
    assert not check(headroom_net_of_accepted=False, demand_headroom_mw=40.0).flag_headroom_identity


def test_nged_ltds_mapping():
    raw = [{"name": "B", "type": "BSP", "voltages": "132-33", "demandFirmCapacity": 90, "demandMaximum": 66,
            "loadConnectionOffersAcceptedCapacity": 15, "demandAvailableCapacity": 24,
            "demandConstraint": "green", "latitude": 52.9, "longitude": -1.1}]
    row = to_rows(CONNECTORS[1], raw, {"url": "u"}, "now")[0]
    assert row["operator"] == "NGED" and row["rag"] == "Green" and row["voltage_kv"] == 132
    assert row["headroom_net_of_accepted"] is False and row["lat"] == 52.9


def test_mixed_date_formats_parse():
    assert not check(source_modified="2026-07-27T18:34:29.977908").flag_stale_source


def test_lines_to_geojson():
    from gridaudit.lines import max_kv, to_geojson
    ways = [{"tags": {"power": "line", "voltage": "400000;132000"},
             "geometry": [{"lat": 52.123456, "lon": -1.654321}, {"lat": 52.2, "lon": -1.7}]},
            {"tags": {"power": "cable", "voltage": "132000"}, "geometry": [{"lat": 51, "lon": 0}]}]
    gj = to_geojson(ways)
    assert len(gj["features"]) == 1 and gj["features"][0]["properties"]["kv"] == 400
    assert gj["features"][0]["geometry"]["coordinates"][0] == [-1.6543, 52.1235]
    assert max_kv(None) is None and max_kv("132000") == 132


def test_failed_tile_is_split_then_cached(tmp_path, monkeypatch):
    import gridaudit.lines as lines
    calls = []
    def fake(tile):
        calls.append(tile)
        return None if len(calls) == 1 else [{"id": len(calls), "tags": {}, "geometry": []}]
    monkeypatch.setattr(lines, "_query", fake)
    ways = lines._tile_ways((50, 0, 52, 2), tmp_path)
    assert len(calls) == 5 and len(ways) == 4
    assert lines._tile_ways((50, 0, 52, 2), tmp_path) == ways and len(calls) == 5  # served from cache


def test_ssen_mapping_keeps_only_upstream_constraints():
    ssen = next(c for c in CONNECTORS if c["operator"] == "SSEN")
    raw = [{"Substation": "X", "Substation Type": "Primary", "Voltage (kV)": "33 / 11",
            "Maximum Observed Gross Demand (MVA)": 10, "Contracted Demand Excl BESS (MVA)": 1,
            "Estimated Demand Headroom (MVA)": 0, "Substation Demand RAG Status": "Red",
            "Demand Constraint": "Substation Thermal Capacity", "Location Latitude": 51.6, "Location Longitude": -0.7},
           {"Substation": "Y", "Demand Constraint": "Upstream Thermal Capacity"}]
    a, b = to_rows(ssen, raw, {"url": "u"}, "now")
    assert a["upstream_constraint"] is None and b["upstream_constraint"] == "Upstream Thermal Capacity"
    assert a["headroom_unit"] == "MVA" and a["firm_capacity_mw"] is None and a["voltage_kv"] == 33


def test_enwl_connectors_need_key_and_map_fields():
    enwl = [c for c in CONNECTORS if c["operator"] == "Electricity North West"]
    assert [c["dataset"] for c in enwl] == ["enwl-pry-heatmap", "enwl-bsp-heatmap"]
    assert all(c["key_env"] == "ENWL_API_KEY" for c in enwl)
    raw = [{"pry_number": "P1", "class": "Primary", "voltage_kv": 33, "demand_headroom_firm_mw": 4.2,
            "thematic_demand_headroom_firm": "Green", "geo_point_2d": {"lat": 53.5, "lon": -2.3}}]
    row = to_rows(enwl[0], raw, {"url": "u"}, "now")[0]
    assert row["site_name"] == "P1" and row["demand_headroom_mw"] == 4.2 and row["lat"] == 53.5


def test_spen_connectors_use_area_specific_coordinates():
    spen = {c["dataset"]: c for c in CONNECTORS if c["operator"] == "SP Energy Networks"}
    assert set(spen) == {"distribution-capacity-heatmaps-spm", "distribution-capacity-heatmaps-spd"}
    raw = [{"name": "M", "type": "Primary", "voltage": "33/11", "demandfirmcapacity": 30, "demandmaximum": 20,
            "demandavailablecapacity": 9, "demandconstraint": "Amber", "latitude": 55.9, "longitude": -3.2}]
    row = to_rows(spen["distribution-capacity-heatmaps-spd"], raw, {"url": "u"}, "now")[0]
    assert row["rag"] == "Amber" and row["voltage_kv"] == 33
    assert row["lat"] == 55.9 and row["firm_capacity_mw"] == 30


def test_lines_outside_england_and_wales_are_dropped():
    from gridaudit.lines import in_england_wales, to_geojson
    assert in_england_wales(-1.5, 52.5) and in_england_wales(-3.2, 51.5)   # Midlands, Cardiff
    assert not in_england_wales(2.0, 50.5) and not in_england_wales(-6.2, 53.3)  # France, Dublin
    france = {"tags": {"power": "line", "voltage": "400000"},
              "geometry": [{"lat": 50.5, "lon": 2.0}, {"lat": 50.6, "lon": 2.1}]}
    assert to_geojson([france])["features"] == []


def test_listed_parent_without_headroom_is_not_missing_and_transmission_is_ignored():
    df = pd.DataFrame([{c: None for c in COLUMNS} | r for r in [
        CLEAN | {"site_name": "P1", "parent_bsp": "B1", "parent_gsp": "NGET"},
        CLEAN | {"site_name": "B1", "demand_headroom_mw": None}]], columns=COLUMNS)
    p = run_checks(df, today=TODAY).set_index("site_name").loc["P1"]
    assert p.parents_missing == 0 and p.limiting_level == "local"
