## What a model knows before and after it attempts a task

AUC for predicting its own correctness, within task type and difficulty band (0.5 is a coin flip).

| agent | accuracy | AUC, confidence before | AUC, self-check after | AUC, two attempts agree | right when they agree | right when they differ |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | 99% | 0.44 | n/a | 0.98 | 100% | 50% |
| claude-sonnet-5-5 | 97% | 0.24 | 0.90 | 0.75 | 99% | 62% |
| openai-gpt-oss-120b | 84% | 0.66 | 0.68 | 0.81 | 95% | 29% |
| deepseek-v4-flash | 66% | 0.60 | n/a | n/a | 100% | 100% |
| openai-gpt-6-luna | 63% | 0.52 | 0.59 | 0.76 | 85% | 23% |
| gemini-3-8-flash | 36% | 0.67 | n/a | 1.00 | 100% | 71% |
| mistral-small-3-2-24b-instruct | 35% | 0.58 | 0.58 | 0.71 | 90% | 22% |
| google-gemma-3-27b-it | 32% | 0.61 | 0.51 | 0.78 | 88% | 11% |
| llama-3.3-70b | 19% | 0.52 | 0.55 | 0.79 | 83% | 6% |
| openai-gpt-4o-mini-2024-07-18 | 8% | 0.61 | 0.70 | 0.62 | 36% | 6% |
| llama-3.2-3b | 3% | 0.79 | 0.55 | 0.70 | 67% | 2% |

## A wrong shipped answer costs 0x the task value

| policy | welfare x1000 | vs planner from records | vs planner + second attempt |
|---|---|---|---|
| planner, priced from records | 20.55 | +0.00 ± 0.00 | +0.88 ± 0.93 |
| planner + self-check | 17.55 | -3.00 ± 0.88 | -2.12 ± 1.04 |
| planner + second attempt | 19.67 | -0.88 ± 0.93 | +0.00 ± 0.00 |
| auction: attempt, self-check, bid | 17.48 | -3.07 ± 1.15 | -2.19 ± 1.10 |
| auction: attempt twice, bid | 19.86 | -0.69 ± 0.98 | +0.19 ± 0.74 |
| auction: attempt, self-check, cross-agent consensus | 19.40 | -1.15 ± 0.90 | -0.27 ± 1.09 |
| auction: sequential bids carrying evidence | 21.36 | +0.81 ± 0.65 | +1.69 ± 0.80 |

## A wrong shipped answer costs 1x the task value

| policy | welfare x1000 | vs planner from records | vs planner + second attempt |
|---|---|---|---|
| planner, priced from records | 18.82 | +0.00 ± 0.00 | +0.54 ± 1.60 |
| planner + self-check | 15.62 | -3.20 ± 1.35 | -2.66 ± 1.58 |
| planner + second attempt | 18.27 | -0.54 ± 1.60 | +0.00 ± 0.00 |
| auction: attempt, self-check, bid | 15.19 | -3.62 ± 2.23 | -3.08 ± 1.55 |
| auction: attempt twice, bid | 18.77 | -0.04 ± 1.94 | +0.50 ± 1.25 |
| auction: attempt, self-check, cross-agent consensus | 18.98 | +0.16 ± 1.53 | +0.71 ± 1.38 |
| auction: sequential bids carrying evidence | 21.01 | +2.19 ± 1.38 | +2.73 ± 1.13 |

## A wrong shipped answer costs 3x the task value

| policy | welfare x1000 | vs planner from records | vs planner + second attempt |
|---|---|---|---|
| planner, priced from records | 14.94 | +0.00 ± 0.00 | +0.90 ± 1.75 |
| planner + self-check | 13.24 | -1.70 ± 1.81 | -0.80 ± 1.62 |
| planner + second attempt | 14.03 | -0.90 ± 1.75 | +0.00 ± 0.00 |
| auction: attempt, self-check, bid | 12.87 | -2.07 ± 2.62 | -1.17 ± 2.15 |
| auction: attempt twice, bid | 14.70 | -0.24 ± 2.88 | +0.66 ± 2.58 |
| auction: attempt, self-check, cross-agent consensus | 17.43 | +2.50 ± 2.03 | +3.40 ± 1.89 |
| auction: sequential bids carrying evidence | 19.99 | +5.05 ± 2.53 | +5.96 ± 2.37 |
