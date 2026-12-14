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

| policy | welfare x1000 | vs planner | 95% of splits | ahead in |
|---|---|---|---|---|
| planner, priced from records | 20.48 | +0.00 | +0.00 to +0.00 | 0/200 |
| planner + self-check | 20.10 | -0.38 | -1.31 to +0.94 | 49/200 |
| planner + second attempt | 20.54 | +0.06 | -1.23 to +1.93 | 94/200 |
| auction: attempt, self-check, bid | 20.53 | +0.05 | -1.51 to +1.72 | 102/200 |
| auction: attempt twice, bid | 20.43 | -0.06 | -1.32 to +1.53 | 87/200 |
| auction: attempt, self-check, cross-agent consensus | 20.68 | +0.19 | -1.51 to +1.75 | 117/200 |
| oracle | 22.33 | +1.85 | +0.61 to +3.55 | 200/200 |

## A wrong shipped answer costs 1x the task value

| policy | welfare x1000 | vs planner | 95% of splits | ahead in |
|---|---|---|---|---|
| planner, priced from records | 19.37 | +0.00 | +0.00 to +0.00 | 0/200 |
| planner + self-check | 19.19 | -0.18 | -1.59 to +2.83 | 66/200 |
| planner + second attempt | 19.82 | +0.44 | -1.65 to +3.49 | 118/200 |
| auction: attempt, self-check, bid | 19.65 | +0.28 | -2.80 to +3.06 | 116/200 |
| auction: attempt twice, bid | 19.72 | +0.34 | -2.38 to +3.27 | 112/200 |
| auction: attempt, self-check, cross-agent consensus | 20.00 | +0.63 | -2.26 to +3.52 | 130/200 |
| oracle | 22.33 | +2.96 | +0.72 to +6.64 | 200/200 |

## A wrong shipped answer costs 3x the task value

| policy | welfare x1000 | vs planner | 95% of splits | ahead in |
|---|---|---|---|---|
| planner, priced from records | 16.58 | +0.00 | +0.00 to +0.00 | 0/200 |
| planner + self-check | 17.06 | +0.48 | -2.12 to +6.07 | 93/200 |
| planner + second attempt | 17.80 | +1.22 | -2.60 to +7.37 | 125/200 |
| auction: attempt, self-check, bid | 17.84 | +1.26 | -5.52 to +6.47 | 133/200 |
| auction: attempt twice, bid | 18.10 | +1.52 | -4.11 to +7.31 | 135/200 |
| auction: attempt, self-check, cross-agent consensus | 18.86 | +2.27 | -3.81 to +7.96 | 159/200 |
| oracle | 22.33 | +5.75 | +1.02 to +13.38 | 200/200 |
