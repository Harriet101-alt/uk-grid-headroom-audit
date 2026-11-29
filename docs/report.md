# Data-quality report

Rows checked: **1852**. Rows with at least one flag: **1043**.

## Sources

| Operator | Status | Source last modified |
|---|---|---|
| Northern Powergrid | ok (670 rows) | 2026-07-27T15:07:19.037000+00:00 |
| NGED | ok (1182 rows) | 2026-07-27T18:34:29.977908 |
| UK Power Networks | skipped (set UKPN_API_KEY; free registration) | - |
| Electricity North West | not yet implemented (records need a free API key) | - |
| SP Energy Networks | not yet implemented (records need a free API key) | - |
| SSEN | not yet implemented (data API did not respond reliably) | - |

## Flags by check

| Check | NGED | Northern Powergrid | Total |
|---|---|---|---|
| No numeric demand headroom value | 0 | 2 | 2 |
| No coordinates, or coordinates outside Great Britain | 0 | 0 | 0 |
| Published headroom is 0 although local capacity remains, with an upstream constraint recorded | 0 | 221 | 221 |
| Published headroom is 0 although demand plus accepted connections already exceed firm capacity | 23 | 18 | 41 |
| Headroom differs by more than 1 MW from the figure implied by the operator's method (other cases) | 684 | 13 | 697 |
| Published headroom is below zero | 0 | 0 | 0 |
| Rated Red but shows more than 20 MW of headroom | 39 | 24 | 63 |
| Accepted demand connections exceed headroom that does not deduct them | 60 | 0 | 60 |
| Rated Green but shows zero or negative headroom | 0 | 118 | 118 |
| Local rating may hide a constraint further up the network | 0 | 289 | 289 |
| Voltage label could not be read as a number | 0 | 0 | 0 |
| Source dataset not updated in the last 12 months, or no update date published | 0 | 0 | 0 |

Flags mark values to review, not corrections. See the README for what each check means.
