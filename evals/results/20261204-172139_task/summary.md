# Task eval

2026-12-04T17:21:39-0600 · git `8e8e107+dirty`

## Scores against hand-written expectations

| solicitation | hand-checked | run | prompt | status | fields right/wrong/missing | field acc | issues found | missed | raised wrongly |
|---|---|---|---|---|---|---|---|---|---|
| FA460026Q0077 | yes | 20261203-124148-8b51a4 | task-v2 | error | 1/0/23 of 24 | 4% | - | G1, G2, G3, G4 | 0 |
| FA460026Q0077 | yes | 20261203-124605-d95918 | task-v2 | error | 1/0/23 of 24 | 4% | - | G1, G2, G3, G4 | 0 |
| FA460026Q0077 | yes | 20261203-143944-72e66b | task-v3 | error | 6/3/15 of 24 | 25% | - | G1, G2, G3, G4 | 0 |
| FA460026Q0077 | yes | 20261203-151708-251b60 | task-v4 | stopped_at_limit | 11/8/5 of 24 | 46% | - | G1, G2, G3, G4 | 2 |
| 7571TE26Q00072 | yes | 20261203-154308-b56946 | task-v4 | error | 6/10/8 of 24 | 25% | - | G1, G2 | 0 |
| FA460026Q0077 | yes | 20261203-163008-9ac085 | task-v5 | error | 10/0/14 of 24 | 42% | - | G1, G2, G3, G4 | 0 |
| FA460026Q0077 | yes | 20261204-164429-5d81b5 | task-v5 | stopped_at_limit | 4/2/18 of 24 | 17% | - | G1, G2, G3, G4 | 8 |

## Spread across repeated runs

| solicitation | prompt | runs | field accuracy per run | range | issue recall | false issues |
|---|---|---|---|---|---|---|
| FA460026Q0077 | task-v2 | 2 | [0.042, 0.042] | 0.0 | [0.0, 0.0] | [0, 0] |
| FA460026Q0077 | task-v3 | 1 | [0.25] | 0.0 | [0.0] | [0] |
| FA460026Q0077 | task-v4 | 1 | [0.458] | 0.0 | [0.0] | [2] |
| 7571TE26Q00072 | task-v4 | 1 | [0.25] | 0.0 | [0.0] | [0] |
| FA460026Q0077 | task-v5 | 2 | [0.417, 0.167] | 0.25 | [0.0, 0.0] | [0, 8] |

## Completion (latest run per solicitation)

| solicitation | status | steps | tool errors | repeated calls | time s | tokens in/out | fields | conflicts | gaps | reason |
|---|---|---|---|---|---|---|---|---|---|---|
| 140A2326Q0259 | error | 8 | 0 | 0 | 1060.3 | 4665/32 | 0/24 | 0 | 0 | model server error: APITimeoutError: Request timed out. |
| 7571TE26Q00072 | error | 30 | 0 | 0 | 1661.7 | 45479/1531 | 15/24 | 0 | 0 | model server error: APITimeoutError: Request timed out. |
| FA460026Q0077 | stopped_at_limit | 46 | 0 | 0 | 1858.4 | 91520/2500 | 10/24 | 0 | 8 | step limit 20 reached |
