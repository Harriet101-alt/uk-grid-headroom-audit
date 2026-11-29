# Data-quality report

Rows checked: **670**. Rows with at least one flag: **311**.

## Sources

| Operator | Status | Source last modified |
|---|---|---|
| Northern Powergrid | ok (670 rows) | 2026-07-27T15:07:19.037000+00:00 |
| UK Power Networks | skipped (set UKPN_API_KEY; free registration) | - |
| NGED | not yet implemented (data requires a registered account) | - |
| SSEN | not yet implemented (data API did not respond reliably) | - |

## Flags by check

| Check | Northern Powergrid | Total |
|---|---|---|
| No numeric demand headroom value | 2 | 2 |
| No coordinates, or coordinates outside Great Britain | 0 | 0 |
| Published headroom is 0 although local capacity remains, with an upstream constraint recorded | 221 | 221 |
| Published headroom is 0 although demand plus accepted connections already exceed firm capacity | 18 | 18 |
| Headroom differs from firm capacity - max demand - accepted demand by more than 1 MW (other cases) | 13 | 13 |
| Published headroom is below zero | 0 | 0 |
| Rated Red but shows more than 20 MW of headroom | 24 | 24 |
| Rated Green but shows zero or negative headroom | 118 | 118 |
| Local rating may hide a constraint further up the network | 289 | 289 |
| Voltage label could not be read as a number | 0 | 0 |
| Source dataset not updated in the last 12 months, or no update date published | 0 | 0 |

Flags are indicators for review, not corrections. See the README for what each check means and why a flag does not necessarily mean the source is wrong.
