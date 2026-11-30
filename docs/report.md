# Data-quality report

Rows checked: **5525**. Rows with at least one flag: **2112**.

## Sources

| Operator | Status | Source last modified |
|---|---|---|
| Northern Powergrid | ok (670 rows) | 2026-07-27T15:07:19.037000+00:00 |
| NGED | ok (1182 rows) | 2026-07-27T18:34:29.977908 |
| SSEN | ok (998 rows) | 2026-11-24T00:44:01.698447 |
| UK Power Networks | ok (967 rows) | 2026-10-19T14:57:51.075000+00:00 |
| Electricity North West | ok (447 rows) | 2026-10-29T14:46:23+00:00 |
| SP Energy Networks | ok (1261 rows) | 2026-06-12T09:35:11+00:00 |

## Flags by check

| Check | Electricity North West | NGED | Northern Powergrid | SP Energy Networks | SSEN | UK Power Networks | Total |
|---|---|---|---|---|---|---|---|
| No numeric demand headroom value | 11 | 0 | 2 | 0 | 99 | 0 | 112 |
| No coordinates, or coordinates outside Great Britain | 0 | 0 | 0 | 2 | 0 | 0 | 2 |
| Published headroom is 0 although local capacity remains, with an upstream constraint recorded | 0 | 0 | 221 | 0 | 0 | 0 | 221 |
| Published headroom is 0 although demand plus accepted connections already exceed firm capacity | 0 | 23 | 18 | 0 | 0 | 0 | 41 |
| Headroom differs by more than 1 MW from the figure implied by the operator's method (other cases) | 0 | 684 | 13 | 140 | 0 | 458 | 1295 |
| Published headroom is below zero | 0 | 0 | 0 | 23 | 0 | 26 | 49 |
| Rated Red but shows more than 20 MW of headroom | 0 | 39 | 24 | 0 | 0 | 0 | 63 |
| Accepted demand connections exceed headroom that does not deduct them | 0 | 60 | 0 | 0 | 0 | 0 | 60 |
| Rated Green but shows zero or negative headroom | 0 | 0 | 118 | 0 | 0 | 5 | 123 |
| Local rating may hide a constraint further up the network | 0 | 0 | 289 | 0 | 336 | 0 | 625 |
| Voltage label could not be read as a number | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| Source dataset not updated in the last 12 months, or no update date published | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

Flags mark values to review, not corrections. See the README for what each check means.
