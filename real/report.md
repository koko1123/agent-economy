12 agents, 180 recorded tasks, 100 replays of 2000 tasks each

## Agents alone (no queueing), and how well they know themselves

| agent | accuracy | stated confidence | confidence AUC | USD per task x1000 | seconds | welfare alone x1000 |
|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 95% | 0.64 | 0.74 | 0.54 | 5 | 20.80 |
| openai-gpt-oss-120b | 84% | 0.85 | 0.78 | 0.26 | 25 | 18.16 |
| claude-sonnet-5-5 | 97% | 0.91 | 0.80 | 5.38 | 4 | 16.74 |
| openai-gpt-6-luna | 63% | 0.98 | 0.45 | 0.36 | 9 | 13.60 |
| deepseek-v4-flash | 66% | 0.94 | 0.82 | 0.59 | 9 | 12.68 |
| mistral-small-3-2-24b-instruct | 35% | 0.95 | 0.54 | 0.33 | 41 | 6.63 |
| google-gemma-3-27b-it | 32% | 0.91 | 0.69 | 0.20 | 27 | 5.96 |
| claude-opus-5-5 | 99% | 0.87 | 0.82 | 16.97 | 7 | 5.73 |
| llama-3.3-70b | 19% | 0.98 | 0.72 | 2.26 | 18 | 1.15 |
| openai-gpt-4o-mini-2024-07-18 | 8% | 0.84 | 0.63 | 0.52 | 14 | 0.88 |
| llama-3.2-3b | 3% | 0.88 | 0.83 | 0.51 | 8 | -0.14 |
| gemini-3-8-flash | 36% | 0.94 | 0.85 | 11.99 | 18 | -5.46 |

Oracle (cheapest correct agent for every task, no queueing): 22.37

## Baseline

| metric | central | lowest_price | reputation |
|---|---|---|---|
| welfare per task (USD x1000) | 21.05 ± 0.04 | 19.44 ± 0.11 | 19.49 ± 0.10 |
| coordinator surplus per task (USD x1000) | 20.90 ± 0.04 | 17.79 ± 0.10 | 17.84 ± 0.10 |
| completed | 98.7% ± 0.1 | 91.5% ± 0.4 | 92.3% ± 0.5 |
| completed, hard third | 97.4% ± 0.1 | 84.4% ± 0.6 | 85.6% ± 0.7 |
| abandoned after 3 failed attempts | 1.3% ± 0.1 | 5.6% ± 0.1 | 5.2% ± 0.2 |
| expired with no taker | 0.0% ± 0.0 | 2.9% ± 0.5 | 2.5% ± 0.4 |
| attempts per task | 1.16 ± 0.00 | 1.49 ± 0.01 | 1.49 ± 0.01 |
| completion time, mean (s) | 13 ± 0 | 318 ± 14 | 298 ± 19 |
| real cost per completed task (USD x1000) | 1.46 ± 0.02 | 1.15 ± 0.01 | 1.29 ± 0.11 |
| share of cost spent on bid calls | 0.0% ± 0.0 | 41.8% ± 0.2 | 42.4% ± 0.3 |
| revenue Gini across agents | 0.713 ± 0.004 | 0.778 ± 0.002 | 0.778 ± 0.003 |
| top agent share of revenue | 60.1% ± 0.7 | 68.2% ± 0.5 | 67.2% ± 0.6 |
| agents still solvent at the end | 12.0 ± 0.0 | 5.9 ± 0.1 | 6.0 ± 0.1 |

Paired welfare differences, USD x1000 per task (95% CI):
  lowest_price - central: -1.61 ± 0.11  (lowest_price ahead in 0/100 replays)
  reputation - central: -1.56 ± 0.10  (reputation ahead in 0/100 replays)
  reputation - lowest_price: +0.05 ± 0.08  (reputation ahead in 62/100 replays)

## Variants (welfare per task, USD x1000)

| variant | central | lowest_price | reputation | bid share of cost (lowest_price) |
|---|---|---|---|---|
| baseline | 21.05 | 19.44 | 19.49 | 42% |
| free_bids | 21.05 | 19.25 | 20.10 | 0% |
| budget_x0.25 | 4.72 | 3.66 | 3.66 | 38% |
| budget_x4 | 88.13 | 75.85 | 80.88 | 43% |
| capital_x10 | 21.05 | 15.41 | 16.35 | 52% |
| recalibrated_bidders | 21.05 | 19.15 | 19.04 | 40% |
| recalibrated_free_bids | 21.05 | 19.76 | 20.35 | 0% |
| bid_deadline_3s | 21.05 | 20.34 | 20.36 | 44% |
| bid_deadline_30s | 21.05 | 18.73 | 18.69 | 40% |
| load_0.5 | 18.98 | 13.80 | 13.81 | 49% |
| load_0.1 | 21.86 | 20.69 | 20.85 | 47% |
