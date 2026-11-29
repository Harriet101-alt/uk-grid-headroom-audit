"""Pipeline entry point: fetch -> normalise -> check -> write outputs.

Usage:  python -m gridaudit.run
"""
import json
from pathlib import Path

from .checks import CHECKS, run_checks, summarise
from .sources import fetch_all

ROOT = Path(__file__).resolve().parents[2]


def to_geojson(df):
    feats = []
    for r in df.to_dict("records"):
        if r["missing_location"]:
            continue
        props = {k: (None if v != v else v) for k, v in r.items() if k not in ("lat", "lon")}
        props["flags"] = [c for c in CHECKS if r[c]]
        feats.append({"type": "Feature",
                      "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                      "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def write_report(checked, status, path):
    s = summarise(checked)
    ops = [c for c in s.columns if c not in ("Check",)]
    lines = ["# Data-quality report", "",
             f"Rows checked: **{len(checked)}**. Rows with at least one flag: "
             f"**{int((checked['flag_count'] > 0).sum())}**.", "",
             "## Sources", "", "| Operator | Status | Source last modified |", "|---|---|---|"]
    mod = checked.groupby("operator")["source_modified"].first().to_dict()
    for k, v in status.items():
        lines.append(f"| {k} | {v} | {mod.get(k, '-') or '-'} |")
    lines += ["", "## Flags by check", "",
              "| Check | " + " | ".join(ops) + " |", "|---|" + "---|" * len(ops)]
    for _, row in s.iterrows():
        lines.append(f"| {row['Check']} | " + " | ".join(str(int(row[o])) for o in ops) + " |")
    lines += ["", "Flags are indicators for review, not corrections. See the README for what each check means "
              "and why a flag does not necessarily mean the source is wrong.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    print("Fetching sources:")
    df, status = fetch_all()
    checked = run_checks(df)
    out = ROOT / "data" / "processed"
    out.mkdir(parents=True, exist_ok=True)
    checked.to_csv(out / "substations_checked.csv", index=False)
    gj = json.dumps(to_geojson(checked))
    (out / "substations_checked.geojson").write_text(gj, encoding="utf-8")
    (ROOT / "docs" / "data.js").write_text("window.SUBSTATIONS = " + gj + ";\n", encoding="utf-8")
    write_report(checked, status, ROOT / "docs" / "report.md")
    print(f"Checked {len(checked)} rows; {int((checked['flag_count'] > 0).sum())} flagged.")
    print(summarise(checked).drop(columns="Check").to_string())


if __name__ == "__main__":
    main()
