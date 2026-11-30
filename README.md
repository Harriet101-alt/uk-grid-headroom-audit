# UK Grid Headroom Audit

A reproducible Python pipeline that downloads UK distribution network operators' published
**demand headroom** data, converts it to one common schema, and runs automated data-quality
checks. The output is a flagged dataset, a [data-quality report](docs/report.md) and an
[interactive map](https://harriet101-alt.github.io/uk-grid-headroom-audit/).

## Why

Published grid-capacity maps are increasingly used to decide where large new loads such as
data centres, heat pumps and EV charging can connect. While mapping substation headroom for
data-centre siting, I found that the figures need careful reading: capacity shown on a map is
not the same as capacity that is available, and operators publish their data on different
dates, with different methods and in different formats. This project makes those issues
visible and testable instead of hiding them.

## What it does

1. **Fetch** each operator's published data directly from its open-data portal, recording the
   source URL, licence, publication date and retrieval time for every row.
2. **Normalise** fields into one schema (`src/gridaudit/schema.py`): site, type, voltage (raw
   label kept alongside a parsed kV value), coordinates, firm capacity, maximum demand,
   accepted demand connections, published headroom, RAG rating and upstream constraint.
3. **Check** every row (`src/gridaudit/checks.py`). Checks **flag** values for review; they
   never silently correct them.
4. **Publish** a CSV and GeoJSON (`data/processed/`), a markdown report and a static map
   (`docs/`).

## Findings so far

2,850 substations from three operators: Northern Powergrid (North East and Yorkshire, July
2026 release), NGED, National Grid Electricity Distribution (East and West Midlands, South
West and South Wales, July 2026 release) and SSEN (Southern England and the North of
Scotland, March 2026 release).

- **The same field means different things for different operators.** Northern Powergrid's
  headroom equals firm capacity − maximum demand − accepted connections, so it already
  deducts demand that has been accepted but not yet built. NGED's does not deduct accepted
  connections, and at 60 NGED substations accepted demand already exceeds the published
  headroom. Comparing the two operators' figures directly would mislead.
- **NGED's headroom often cannot be reproduced from its own published fields.** At 684 of
  1,182 NGED substations (58%), the published figure differs by more than 1 MW from firm
  capacity − maximum demand, with or without accepted connections, so the method behind it
  is not documented in the data.
- **Northern Powergrid's headroom combines local and upstream limits, but its colour rating
  does not.** At 221 substations, published headroom is 0 MW although local capacity remains,
  because a constraint is recorded further up the network; 107 of these are still rated
  Green. Of the 118 substations rated Green with zero headroom, 116 have an upstream
  constraint recorded.
- **Over-committed sites are published as zero, not negative** (41 substations), hiding the
  size of the shortfall.
- **63 substations are rated Red while showing more than 20 MW of headroom** (39 NGED, 24
  Northern Powergrid), suggesting the ratings reflect other constraints.

- **Units and fields differ too.** SSEN publishes headroom in MVA rather than MW, gives
  transformer ratings only as text (e.g. "2 x 15 / 30MVA") instead of a numeric firm
  capacity, and publishes no headroom figure for its 99 grid supply points.

These are flags for review, not claims that the source is wrong.

## Sources

| Operator | Region | Dataset | Access | Status |
|---|---|---|---|---|
| Northern Powergrid | North East, Yorkshire | [Heat Map Data - Table](https://northernpowergrid.opendatasoft.com/explore/dataset/heatmapdatatable/) | Open | Implemented |
| NGED (National Grid Electricity Distribution) | East and West Midlands, South West, South Wales | [LTDS Capacity Heatmap](https://connecteddata.nationalgrid.co.uk/dataset/ltds-capacity-heatmap) | Open | Implemented |
| UK Power Networks | London, South East, East | [LTDS Capacity Heatmap](https://ukpowernetworks.opendatasoft.com/explore/dataset/ukpn-capacity-heatmap/) | Free API key | Implemented; runs when `UKPN_API_KEY` is set |
| Electricity North West | North West | Primary, BSP and GSP heat maps | Free API key | Planned |
| SP Energy Networks | Merseyside, Cheshire, North Wales | Distribution capacity heat map | Free API key | Planned |
| SSEN Distribution | Southern England, North of Scotland | [Headroom Dashboard Data](https://data-api.ssen.co.uk/dataset/generation-availability-and-network-capacity) (CC BY 4.0) | Open | Implemented |

Access differs by operator, which is itself a barrier to building a GB-wide view.

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -e ".[test]"
.venv/bin/python -m gridaudit.run          # fetch, check, write outputs
.venv/bin/pytest -q                        # unit tests for every check
```

Optional: `export UKPN_API_KEY=...` to include UK Power Networks.

## Checks

| Check | Meaning |
|---|---|
| `missing_headroom` | No numeric headroom value |
| `missing_location` | No coordinates, or coordinates outside Great Britain |
| `headroom_zeroed_upstream` | Headroom published as 0 although local capacity remains, with an upstream constraint recorded |
| `headroom_floored` | Headroom published as 0 although demand plus accepted connections exceed firm capacity |
| `headroom_identity` | Headroom differs by more than 1 MW from the figure implied by the operator's method (other cases) |
| `accepted_exceeds_headroom` | Accepted demand connections exceed headroom that does not deduct them |
| `negative_headroom` | Published headroom below zero |
| `rag_red_with_headroom` | Rated Red with more than 20 MW of headroom |
| `rag_green_without_headroom` | Rated Green with zero or negative headroom |
| `upstream_constraint` | A constraint is recorded further up the network |
| `voltage_unparsed` | Voltage label cannot be read as a number |
| `stale_source` | Source not updated in 12 months, or no update date published |

## Limitations

- Headroom figures are modelled planning values at a point in time, not live measurements.
- Operators define headroom, firm capacity and ratings differently; comparisons between
  operators need each method documented first.
- Substations are mapped as points; the area each one serves depends on network topology.
- Transmission-level constraints and the national connection queue are only partly visible
  in distribution data.

## Roadmap

- UK Power Networks (London, South East, East) and Electricity North West connectors, for full coverage of England.
- Side-by-side documentation of each operator's headroom method.
- Compare each new release with the previous one and report changes.
- Join to connection-queue registers.

## How it was built

Developed with Claude Code. Every check has a unit test, and the findings above were
checked against the source records.

## Licence and attribution

Code: MIT. Data in `data/processed/` and `docs/` is derived from Northern Powergrid open data
(Northern Powergrid Open Data Licence v1.0), NGED open data (WPD Open Data Licence) and SSEN
open data (CC BY 4.0); contains Northern Powergrid, National Grid Electricity Distribution
and SSEN data. Power lines © OpenStreetMap contributors (ODbL). Map tiles ©
OpenStreetMap contributors.
