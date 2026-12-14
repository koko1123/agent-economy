
## arrival rate 1x

| design | welfare x1000 | vs planner | ahead in | completed | attempts | time (s) | bid share of cost |
|---|---|---|---|---|---|---|---|
| Central planner | 21.02 | +0.00 ± 0.00 | 0/60 | 98.8% | 1.15 | 13 | 0% |
| v1  Lowest bid wins, LLM states its confidence | 19.47 | -1.55 ± 0.12 | 0/60 | 91.9% | 1.49 | 320 | 42% |
| v2  Score bids by expected surplus | 18.99 | -2.03 ± 0.12 | 0/60 | 95.7% | 1.39 | 110 | 46% |
| v3  Coordinator pays the bid fees | 14.08 | -6.94 ± 0.15 | 0/60 | 97.1% | 1.34 | 25 | 66% |
| v4  Invite only the top-ranked agent to bid | 19.43 | -1.59 ± 0.06 | 0/60 | 98.8% | 1.18 | 20 | 43% |
| v5  No bid call: agents quote from their own record | 21.09 | +0.07 ± 0.03 | 45/60 | 98.7% | 1.16 | 13 | 0% |
| Planner given the same reserve price | 21.05 | +0.03 ± 0.03 | 33/60 | 98.7% | 1.16 | 13 | 0% |

## arrival rate 2x

| design | welfare x1000 | vs planner | ahead in | completed | attempts | time (s) | bid share of cost |
|---|---|---|---|---|---|---|---|
| Central planner | 19.03 | +0.00 ± 0.00 | 0/60 | 96.1% | 1.53 | 37 | 0% |
| v1  Lowest bid wins, LLM states its confidence | 13.67 | -5.35 ± 0.15 | 0/60 | 74.3% | 1.09 | 541 | 49% |
| v2  Score bids by expected surplus | 13.74 | -5.28 ± 0.14 | 0/60 | 74.4% | 1.08 | 543 | 49% |
| v3  Coordinator pays the bid fees | 12.16 | -6.87 ± 0.19 | 0/60 | 96.9% | 1.31 | 314 | 55% |
| v4  Invite only the top-ranked agent to bid | 15.71 | -3.32 ± 0.17 | 0/60 | 97.7% | 1.18 | 295 | 42% |
| v5  No bid call: agents quote from their own record | 19.90 | +0.88 ± 0.10 | 60/60 | 97.0% | 1.50 | 29 | 0% |
| Planner given the same reserve price | 19.62 | +0.59 ± 0.10 | 55/60 | 96.6% | 1.52 | 34 | 0% |

## arrival rate 3x

| design | welfare x1000 | vs planner | ahead in | completed | attempts | time (s) | bid share of cost |
|---|---|---|---|---|---|---|---|
| Central planner | 16.77 | +0.00 ± 0.00 | 0/60 | 86.7% | 1.39 | 462 | 0% |
| v1  Lowest bid wins, LLM states its confidence | 8.53 | -8.24 ± 0.21 | 0/60 | 47.9% | 0.73 | 601 | 51% |
| v2  Score bids by expected surplus | 8.46 | -8.32 ± 0.20 | 0/60 | 47.3% | 0.72 | 602 | 51% |
| v3  Coordinator pays the bid fees | 7.30 | -9.48 ± 0.24 | 0/60 | 68.6% | 0.92 | 540 | 60% |
| v4  Invite only the top-ranked agent to bid | 10.71 | -6.06 ± 0.25 | 0/60 | 71.8% | 0.85 | 501 | 45% |
| v5  No bid call: agents quote from their own record | 17.92 | +1.15 ± 0.19 | 54/60 | 88.4% | 1.41 | 462 | 0% |
| Planner given the same reserve price | 17.18 | +0.41 ± 0.21 | 41/60 | 85.8% | 1.38 | 475 | 0% |
