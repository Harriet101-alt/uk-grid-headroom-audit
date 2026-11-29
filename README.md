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

## Findings so far (Northern Powergrid, data published July 2026)

For 670 substations:

- **Headroom combines local and upstream limits, but the colour rating does not.** At 221
  substations, published headroom is 0 MW even though firm capacity minus maximum demand and
  accepted connections leaves local capacity, because a constraint is recorded further up the
  network (at the grid supply point or on the transmission network). Of the 118 substations
  rated **Green with zero headroom**, 116 have an upstream constraint recorded. A user reading only the
  colour would overestimate available capacity.
- **Over-committed sites are published as zero, not negative.** At 18 substations, maximum
  demand plus accepted connections already exceeds firm capacity, but published headroom is
  0 MW, so the size of the shortfall is not visible.
- **24 substations are rated Red while showing more than 20 MW of headroom**, which suggests
  the rating reflects constraints other than demand headroom.
- **For most other sites the published figure can be reproduced** as firm capacity − maximum
  demand − accepted demand, which confirms that this operator's headroom is net of accepted
  connections. 13 remaining sites differ by more than 1 MW for unexplained reasons.

These are flags for review, not claims that the source is wrong.

## Sources

| Operator | Dataset | Access | Status |
|---|---|---|---|
| Northern Powergrid | [Heat Map Data - Table](https://northernpowergrid.opendatasoft.com/explore/dataset/heatmapdatatable/) | Open | Implemented |
| UK Power Networks | [LTDS Capacity Heatmap](https://ukpowernetworks.opendatasoft.com/explore/dataset/ukpn-capacity-heatmap/) (CC BY 4.0) | Free API key | Implemented; runs when `UKPN_API_KEY` is set |
| National Grid Electricity Distribution | Network Capacity Map (Connected Data portal) | Registered account | Planned |
| SSEN Distribution | Data portal | API unreliable when tested | Planned |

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
| `headroom_identity` | Headroom differs from firm − max demand − accepted demand by more than 1 MW (other cases) |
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

- NGED and SSEN connectors; side-by-side method comparison across operators.
- Compare each new release with the previous one and report changes.
- Join to connection-queue registers.

## How it was built

Developed with Claude Code. Every check has a unit test, and the findings above were
checked against the source records.

## Licence and attribution

Code: MIT. Data in `data/processed/` and `docs/` is derived from Northern Powergrid open data
(Northern Powergrid Open Data Licence v1.0); contains Northern Powergrid data. Map tiles ©
OpenStreetMap contributors.
