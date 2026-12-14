## What a model knows before and after it attempts a task

AUC for predicting its own correctness, within task type and difficulty band (0.5 is a coin flip).

| agent | accuracy | AUC, confidence before | AUC, self-check after | AUC, two attempts agree | right when they agree | right when they differ |
|---|---|---|---|---|---|---|
| claude-opus-5-5 | 99% | 0.44 | n/a | 0.98 | 100% | 50% |
| claude-sonnet-5-5 | 97% | 0.24 | 0.90 | 0.75 | 99% | 62% |
| claude-haiku-5-5 | 95% | 0.56 | 1.00 | 0.74 | 98% | 64% |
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
| planner, priced from records | 21.32 | +0.00 ± 0.00 | +0.79 ± 0.25 |
| planner + self-check | 20.62 | -0.70 ± 0.36 | +0.09 ± 0.27 |
| planner + second attempt | 20.53 | -0.79 ± 0.25 | +0.00 ± 0.00 |
| auction: attempt, self-check, bid | 21.09 | -0.23 ± 0.37 | +0.56 ± 0.43 |
| auction: attempt twice, bid | 20.66 | -0.67 ± 0.47 | +0.12 ± 0.51 |
| auction: attempt, self-check, cross-agent consensus | 21.11 | -0.21 ± 0.37 | +0.57 ± 0.43 |
| auction: sequential bids carrying evidence | 21.37 | +0.05 ± 0.43 | +0.84 ± 0.47 |

## A wrong shipped answer costs 1x the task value

| policy | welfare x1000 | vs planner from records | vs planner + second attempt |
|---|---|---|---|
| planner, priced from records | 20.84 | +0.00 ± 0.00 | +0.92 ± 0.50 |
| planner + self-check | 20.34 | -0.50 ± 0.67 | +0.42 ± 0.69 |
| planner + second attempt | 19.91 | -0.92 ± 0.50 | +0.00 ± 0.00 |
| auction: attempt, self-check, bid | 20.67 | -0.17 ± 0.72 | +0.75 ± 0.81 |
| auction: attempt twice, bid | 20.16 | -0.68 ± 0.91 | +0.25 ± 0.98 |
| auction: attempt, self-check, cross-agent consensus | 20.75 | -0.09 ± 0.70 | +0.84 ± 0.80 |
| auction: sequential bids carrying evidence | 20.99 | +0.15 ± 0.85 | +1.08 ± 0.92 |

## A wrong shipped answer costs 3x the task value

| policy | welfare x1000 | vs planner from records | vs planner + second attempt |
|---|---|---|---|
| planner, priced from records | 19.64 | +0.00 ± 0.00 | +0.40 ± 1.37 |
| planner + self-check | 19.27 | -0.37 ± 0.93 | +0.03 ± 0.89 |
| planner + second attempt | 19.24 | -0.40 ± 1.37 | +0.00 ± 0.00 |
| auction: attempt, self-check, bid | 19.79 | +0.15 ± 1.35 | +0.56 ± 0.96 |
| auction: attempt twice, bid | 19.14 | -0.50 ± 1.91 | -0.10 ± 1.59 |
| auction: attempt, self-check, cross-agent consensus | 19.83 | +0.19 ± 1.22 | +0.59 ± 0.82 |
| auction: sequential bids carrying evidence | 20.23 | +0.59 ± 1.80 | +0.99 ± 1.51 |
