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
3. **Follow the network up** (`src/gridaudit/network.py`): link each substation to its
   parent bulk supply point (BSP) and grid supply point (GSP) by name, and take the lowest
   headroom on that path as its **effective headroom**, recording where the limit sits.
   Parents that are not in the published data are flagged, not guessed.
4. **Check** every row (`src/gridaudit/checks.py`). Checks **flag** values for review; they
   never silently correct them.
5. **Publish** a CSV and GeoJSON (`data/processed/`), a markdown report and a static map
   (`docs/`). The map also shows 13,500 power lines and cables at 132–400 kV in England and
   Wales from OpenStreetMap (`python -m gridaudit.lines`), as context only.

## Findings so far

5,525 substations from all six distribution network operators in Great Britain: Northern
Powergrid, NGED (National Grid Electricity Distribution), SSEN, UK Power Networks,
Electricity North West and SP Energy Networks.

- **The same field means different things for different operators.** Northern Powergrid's
  headroom deducts demand connections already accepted; NGED's does not, and at 60 NGED
  substations accepted demand already exceeds published headroom. Comparing operators'
  figures directly would mislead.
- **Headroom often cannot be reproduced from the operator's own published fields.** It
  differs by more than 1 MW from firm capacity − maximum demand (with or without accepted
  connections) at 684 of 1,182 NGED substations (58%), 458 of 967 UK Power Networks
  substations and 140 of 1,261 SP Energy Networks substations.
- **Some operators publish too little to check at all.** Electricity North West publishes
  headroom without firm capacity or demand; SSEN gives transformer ratings only as text,
  publishes headroom in MVA rather than MW, and gives no headroom for its 99 grid supply points.
- **Ratings and headroom disagree.** At 221 Northern Powergrid substations headroom is
  published as 0 MW because of a constraint further up the network, yet 107 of them are still
  rated Green; 63 substations are rated Red with more than 20 MW of headroom.
- **Over-committed or negative values are handled inconsistently.** 41 substations are
  published as 0 MW although demand already exceeds capacity, while 49 others (UK Power
  Networks and SP Energy Networks) publish negative headroom.

- **Only some operators build upstream limits into published headroom.** Following each
  substation up to its BSP and GSP changes nothing for Northern Powergrid or SSEN, whose
  figures already reflect upstream limits. For NGED, 95 primaries show more than 1 MW more
  headroom than their BSP can supply, 13 of them rated Green; and NGED publishes no GSP data,
  so the top of its network cannot be checked.

These are flags for review, not claims that the source is wrong.

## Sources

| Operator | Region | Dataset | Access |
|---|---|---|---|
| Northern Powergrid | North East, Yorkshire | [Heat Map Data - Table](https://northernpowergrid.opendatasoft.com/explore/dataset/heatmapdatatable/) | Open |
| NGED | East and West Midlands, South West, South Wales | [LTDS Capacity Heatmap](https://connecteddata.nationalgrid.co.uk/dataset/ltds-capacity-heatmap) | Open |
| SSEN | Southern England, North of Scotland | [Headroom Dashboard Data](https://data-api.ssen.co.uk/dataset/generation-availability-and-network-capacity) | Open |
| UK Power Networks | London, South East, East | [LTDS Capacity Heatmap](https://ukpowernetworks.opendatasoft.com/explore/dataset/ukpn-capacity-heatmap/) | Free API key (`UKPN_API_KEY`) |
| Electricity North West | North West | [Primary](https://electricitynorthwest.opendatasoft.com/explore/dataset/enwl-pry-heatmap/) and [BSP](https://electricitynorthwest.opendatasoft.com/explore/dataset/enwl-bsp-heatmap/) heat maps | Free API key (`ENWL_API_KEY`) |
| SP Energy Networks | Merseyside, Cheshire, North Wales; southern Scotland | [SPM](https://spenergynetworks.opendatasoft.com/explore/dataset/distribution-capacity-heatmaps-spm/) and [SPD](https://spenergynetworks.opendatasoft.com/explore/dataset/distribution-capacity-heatmaps-spd/) heat maps | Free API key (`SPEN_API_KEY`) |

Access differs by operator, which is itself a barrier to building a GB-wide view.

## Run it

```bash
python -m venv .venv
.venv/bin/pip install -e ".[test]"
.venv/bin/python -m gridaudit.run          # fetch, check, write outputs
.venv/bin/pytest -q                        # unit tests for every check
```

Three operators need a free account and API key. Set them in your shell before running
(`export UKPN_API_KEY=...`, `ENWL_API_KEY`, `SPEN_API_KEY`); without them those sources are
skipped and reported. Add `--lines` to also download power lines from OpenStreetMap.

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
| `overstated_by_upstream` | Published headroom is more than 1 MW above the effective headroom at the BSP or GSP |
| `green_without_effective_headroom` | Rated Green although its BSP or GSP has no headroom |
| `parent_not_found` | A named parent BSP or GSP is not in the operator's published data |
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

- Side-by-side documentation of each operator's headroom method.
- Compare each new release with the previous one and report changes.
- Join to connection-queue registers.

## How it was built

Developed with Claude Code. Every check has a unit test, and the findings above were
checked against the source records.

## Licence and attribution

Code: MIT. Data in `data/processed/` and `docs/` is derived from the operators' open data:
Northern Powergrid (Northern Powergrid Open Data Licence v1.0); National Grid Electricity
Distribution (WPD Open Data Licence); SSEN, UK Power Networks, Electricity North West and SP
Energy Networks (CC BY 4.0). Contains data from each of these operators. Map tiles and power
lines © OpenStreetMap contributors (ODbL).
