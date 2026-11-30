"""Power lines and cables at 132 kV and above in England and Wales, from OpenStreetMap (ODbL).

Usage: python -m gridaudit.lines   (downloads lines only; finished tiles are cached)

Used as map context only; the checks do not depend on it.
"""
import json
import time
from pathlib import Path

import requests

SERVERS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
HEADERS = {"User-Agent": "uk-grid-headroom-audit/0.1 (open-data research)"}
# England and Wales split into tiles (south, west, north, east) so each query stays small.
TILES = [(lat, lon, lat + 1.5, lon + 2.0) for lat in (49.8, 51.3, 52.8, 54.3) for lon in (-6.0, -4.0, -2.0, 0.0)]
QUERY = """[out:json][timeout:180];
way["power"~"^(line|cable)$"]["voltage"~"(^|;)(132000|275000|400000)(;|$)"]({},{},{},{});
out tags geom qt;"""


def max_kv(voltage):
    """Return the highest voltage in kV from an OSM tag such as '400000;132000'."""
    volts = [int(v) for v in str(voltage or "").split(";") if v.strip().isdigit()]
    return max(volts) // 1000 if volts else None


# Rough boxes (south, west, north, east) outside England and Wales that the tiles overlap.
EXCLUDE = [(48.0, 1.5, 51.1, 3.0),     # northern France
           (51.4, -8.0, 55.4, -5.45),  # Ireland
           (54.03, -4.85, 54.42, -4.3),  # Isle of Man
           (54.98, -6.0, 56.0, -3.05)]  # south-west Scotland


def in_england_wales(lon, lat):
    """True unless the point falls in one of the EXCLUDE boxes."""
    return not any(s <= lat <= n and w <= lon <= e for s, w, n, e in EXCLUDE)


def to_geojson(elements, precision=4):
    """Convert Overpass ways to GeoJSON lines, rounding coordinates to keep the file small."""
    features = []
    for way in elements:
        coords = [[round(p["lon"], precision), round(p["lat"], precision)] for p in way.get("geometry", [])]
        if len(coords) < 2 or not any(in_england_wales(*c) for c in coords):
            continue
        tags = way.get("tags", {})
        features.append({"type": "Feature",
                         "geometry": {"type": "LineString", "coordinates": coords},
                         "properties": {"kind": tags.get("power"), "kv": max_kv(tags.get("voltage")),
                                        "operator": tags.get("operator")}})
    return {"type": "FeatureCollection", "features": features}


def _query(tile):
    """Run one tile's query on each server in turn; return elements, or None if all fail."""
    for server in SERVERS:
        try:
            resp = requests.post(server, data={"data": QUERY.format(*tile)}, headers=HEADERS, timeout=240)
            resp.raise_for_status()
            return resp.json()["elements"]
        except (requests.RequestException, ValueError):
            time.sleep(5)
    return None


def _split(tile):
    """Split a tile (south, west, north, east) into four quarters."""
    s, w, n, e = tile
    mid_lat, mid_lon = (s + n) / 2, (w + e) / 2
    return [(s, w, mid_lat, mid_lon), (s, mid_lon, mid_lat, e), (mid_lat, w, n, mid_lon), (mid_lat, mid_lon, n, e)]


def _tile_ways(tile, cache, depth=1):
    """Return a tile's ways from the cache or Overpass, splitting it once if the query fails."""
    path = cache / ("_".join(f"{v:g}" for v in tile) + ".json")
    if path.exists():
        return json.loads(path.read_text())
    ways = _query(tile)
    if ways is None and depth > 0:
        parts = [_tile_ways(t, cache, depth - 1) for t in _split(tile)]
        ways = None if None in parts else [w for part in parts for w in part]
    if ways is not None:
        path.write_text(json.dumps(ways))
    return ways


def fetch_lines(cache, log=print):
    """Download 132 kV+ lines and cables tile by tile (cached in `cache`) as GeoJSON.

    Returns (geojson, failed_tiles); failed tiles are reported, not fatal.
    """
    cache.mkdir(parents=True, exist_ok=True)
    ways, failed = {}, []
    for i, tile in enumerate(TILES, 1):
        got = _tile_ways(tile, cache)
        if got is None:
            failed.append(tile)
        for way in got or []:
            ways[way["id"]] = way
        log(f"  Power lines: tile {i}/{len(TILES)}, {len(ways)} ways so far" + (" (tile failed)" if got is None else ""))
    return to_geojson(ways.values()), failed


def main():
    """Download lines only and write docs/lines.js (leaves substation outputs untouched)."""
    root = Path(__file__).resolve().parents[2]
    lines, failed = fetch_lines(root / "data/raw/osm_lines")
    (root / "docs/lines.js").write_text(f"window.LINES = {json.dumps(lines)};\n", encoding="utf-8")
    print(f"  Power lines: {len(lines['features'])} ways; failed tiles: {failed or 'none'}")


if __name__ == "__main__":
    main()
