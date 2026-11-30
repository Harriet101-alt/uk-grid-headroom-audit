"""Pipeline entry point: fetch, check, and write the CSV, GeoJSON, report and map data.

Usage: python -m gridaudit.run [--lines]   (--lines also downloads power lines from OpenStreetMap)
"""
import json
import sys
from pathlib import Path

import pandas as pd

from .checks import CHECKS, DESCRIPTIONS, run_checks, summarise
from .schema import COLUMNS
from .lines import fetch_lines
from .sources import fetch_all

ROOT = Path(__file__).resolve().parents[2]


def to_geojson(checked):
    """Return located rows as a GeoJSON FeatureCollection with a `flags` list per feature."""
    features = []
    for r in checked[~checked.flag_missing_location].to_dict("records"):
        props = {k: (None if v != v else v) for k, v in r.items()
                 if k in COLUMNS and k not in ("lat", "lon")}
        props["flags"] = [n for n in CHECKS if r[f"flag_{n}"]]
        features.append({"type": "Feature", "properties": props,
                         "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]}})
    return {"type": "FeatureCollection", "features": features}


def report(checked, status):
    """Return the data-quality report as markdown."""
    modified = checked.groupby("operator").source_modified.first().to_dict()
    summary = summarise(checked)
    lines = [
        "# Data-quality report", "",
        f"Rows checked: **{len(checked)}**. Rows with at least one flag: "
        f"**{int((checked.flag_count > 0).sum())}**.", "",
        "## Sources", "", "| Operator | Status | Source last modified |", "|---|---|---|",
        *[f"| {op} | {s} | {modified.get(op) or '-'} |" for op, s in status.items()],
        "", "## Flags by check", "",
        "| Check | " + " | ".join(summary.columns) + " |", "|---|" + "---|" * len(summary.columns),
        *[f"| {check} | " + " | ".join(str(int(v)) for v in row) + " |" for check, row in summary.iterrows()],
        "", "Flags mark values to review, not corrections. See the README for what each check means.", "",
    ]
    return "\n".join(lines)


def main():
    """Run the pipeline and write all outputs."""
    rows, status = fetch_all()
    for op, s in status.items():
        print(f"  {op}: {s}")
    checked = run_checks(pd.DataFrame(rows, columns=COLUMNS))
    geojson = json.dumps(to_geojson(checked))

    (ROOT / "data/processed").mkdir(parents=True, exist_ok=True)
    checked.to_csv(ROOT / "data/processed/substations_checked.csv", index=False)
    (ROOT / "data/processed/substations_checked.geojson").write_text(geojson, encoding="utf-8")
    (ROOT / "docs/data.js").write_text(f"window.SUBSTATIONS = {geojson};\n", encoding="utf-8")
    (ROOT / "docs/checks.js").write_text(f"window.CHECKS = {json.dumps(DESCRIPTIONS)};\n", encoding="utf-8")
    (ROOT / "docs/report.md").write_text(report(checked, status), encoding="utf-8")
    print(summarise(checked).to_string())

    if "--lines" in sys.argv:
        lines, failed = fetch_lines(ROOT / "data/raw/osm_lines")
        (ROOT / "docs/lines.js").write_text(f"window.LINES = {json.dumps(lines)};\n", encoding="utf-8")
        print(f"  Power lines: {len(lines['features'])} ways; failed tiles: {failed or 'none'}")


if __name__ == "__main__":
    main()
