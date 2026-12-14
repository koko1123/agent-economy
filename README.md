# agent-economy

A small simulation of autonomous agents competing for work, built to answer one question:
can a market of competing agents outperform a centrally orchestrated swarm?

The agents here are a stochastic model, not LLMs. Python 3.12, standard library only.

![The same 12 agents and task stream replayed under a central planner, a lowest-price auction and a reputation-weighted auction](docs/race.gif)

```
make run      # baseline, 30 seeds, about 30 seconds
make sweep    # sensitivity to evaluator noise, overconfidence, load, swarm size, capital
make test
make visuals  # re-render the GIFs and charts in docs/ (needs uv, which fetches Pillow)
```

`docs/index.html` is an interactive version of the replay: serve `docs/` with
`python3 -m http.server -d docs` and open it.

## The model

A coordinator publishes tasks, each with a type, a difficulty, and a budget. Twelve agents
each have a hidden skill per task type, a hidden real cost per unit of work, a speed, and a
private bias on how well they think they will do. Better agents cost more on average. A
noisy evaluator scores finished work from 0 to 1 and accepts it at 0.5 or above. A rejected
task is retried up to three times, and an open task expires 100 ticks after arrival.

The coordinator keeps a track record per agent per (task type, difficulty band) from the
evaluator's scores. All three mechanisms see the same record.

| mechanism | who decides | payment |
|---|---|---|
| `central` | Planner picks the idle agent with the best expected net value from its own learned pass rates and costs, and holds the task if none is positive. | Real cost plus 10%, pass or fail. |
| `lowest_price` | Idle agents bid; lowest bid within budget wins. | The bid, only if the work is accepted. |
| `reputation` | Idle agents bid; highest reputation^2 / bid wins. | The bid, only if the work is accepted. |

An agent bids its expected cost divided by its own estimate of passing, plus a margin that
drifts up when it wins and down when it loses. It must hold enough capital to front the
cost, and it goes bust if its capital falls below zero.

Each seed replays the same agents and the same task stream under all three mechanisms.

## Results (30 seeds, mean ± 95% CI)

![Six bar charts comparing the three mechanisms across 30 seeds](docs/results.png)

| metric | central | lowest_price | reputation |
|---|---|---|---|
| completed | 89.8% ± 2.2 | 82.1% ± 2.6 | 82.1% ± 2.6 |
| completed, hard third of tasks | 69.5% ± 7.1 | 44.7% ± 7.3 | 44.8% ± 7.3 |
| abandoned after 3 failed attempts | 4.1% ± 0.5 | 1.4% ± 0.2 | 1.3% ± 0.2 |
| expired with no taker | 6.1% ± 2.2 | 16.5% ± 2.6 | 16.6% ± 2.6 |
| quality of accepted work (0-1) | 0.774 ± 0.006 | 0.787 ± 0.005 | 0.799 ± 0.005 |
| attempts per task | 1.29 ± 0.04 | 1.04 ± 0.03 | 1.02 ± 0.03 |
| completion time, mean (ticks) | 11.1 ± 1.6 | 10.0 ± 1.8 | 9.9 ± 1.8 |
| real resource cost per completed task | 8.12 ± 0.23 | 6.25 ± 0.23 | 6.31 ± 0.23 |
| coordinator spend per completed task | 8.93 ± 0.25 | 7.56 ± 0.27 | 7.77 ± 0.27 |
| coordinator surplus per task | 3.66 ± 0.28 | 4.10 ± 0.25 | 4.05 ± 0.24 |
| welfare per task (value - resources) | 4.39 ± 0.29 | 5.18 ± 0.28 | 5.25 ± 0.29 |
| revenue Gini across agents | 0.347 ± 0.018 | 0.492 ± 0.021 | 0.514 ± 0.023 |
| top agent share of revenue | 18.6% ± 1.1 | 26.2% ± 2.0 | 27.0% ± 2.0 |
| agents still solvent at the end | 12.0 | 11.1 ± 0.4 | 10.9 ± 0.3 |

Paired welfare differences per seed: lowest_price beats central by 0.79 ± 0.16 and
reputation beats central by 0.86 ± 0.16, roughly 18 to 20%. Central was the best mechanism
on welfare in 0 of 30 seeds. Reputation versus lowest_price is +0.07 ± 0.12, which is not
distinguishable from zero.

What the numbers say:

- Both markets beat the planner on welfare, cost, and time. The gain comes from agents
  pricing in what only they know: their own cost and their fit to this particular task.
  The planner has to learn the same thing from outcomes, and it burns 30% more resources
  per completed task, partly from failed attempts and partly because it takes harder work.
- The planner finishes more work, and the gap is all in the hard third of tasks (70%
  against 45%). Most of that gap is capital starvation. An agent paid only on success has
  to front the cost of the work, so a run of rejections can leave a skilled agent solvent
  but unable to bid; 2 to 4 of the 12 agents end a market run that way. With ten times the
  starting capital the markets complete 90% of tasks and 68% of hard ones, level with the
  planner, and still lead it on welfare (5.16 and 5.23 against 4.47 over 10 seeds).
- Weighting bids by reputation barely moves welfare here. It buys a little quality (0.799
  against 0.787) for a little more spend. Pay-on-success already makes bad agents price
  themselves out or go bust, so reputation has little left to add.
- Markets concentrate income. Revenue Gini rises from 0.35 to about 0.50, the top agent
  takes 26 to 27% of revenue against 19%, and about one agent in twelve goes bust.

The sweep (`make sweep`, 10 seeds per point) shows the ordering holds across evaluator
noise 0 to 0.5, overconfidence spread 0 to 2, load 0.5 to 2 tasks per tick, 4 to 30 agents,
and starting capital 15 to 500. The market's lead grows as the evaluator gets noisier (the
planner's learned record degrades; self-knowledge does not) and shrinks with more agents or
with thin starting capital. Reputation weighting helps most at moderate overconfidence and
stops helping at an overconfidence spread of 2.

## The three modes

| Central planner | Lowest-price auction | Reputation-weighted auction |
|---|---|---|
| ![Central planner replay](docs/central.gif) | ![Lowest-price auction replay](docs/lowest_price.gif) | ![Reputation-weighted auction replay](docs/reputation.gif) |

Each clip is seed 4, ticks 1500 to 2099. Agents are sorted by hidden skill, best first.
A green outline means the evaluator accepted the work and red means it rejected it. In
both auctions the most skilled agent, A11, sits idle with a capital of 1.

## Caveats

- The result depends on agents knowing their own odds better than the coordinator can
  learn them. Bias is modelled as noise around the truth; if real agents are uniformly
  overconfident or cannot estimate their own fit, the market's edge goes away.
- The two payment rules differ (cost-plus against pay-on-success), so `central` versus
  the markets changes information and incentives at once. Welfare ignores payments and is
  the fair comparison; coordinator spend is not.
- Agents bid honestly from a fixed rule. Nobody colludes, sandbags, or games the evaluator.
- No entry of new agents, so a bust agent is capacity lost for the rest of the run.
- The central planner's exploration bonus was tuned over five values and set to the best
  one for it (zero). The reputation exponent was not tuned; values from 1 to 4 scored
  within noise of each other.

## Next

- An informed planner that sees agents' confidence reports, to split the information
  effect from the incentive effect.
- Working-capital credit or partial payment on failure, so skilled agents are not shut out
  by a bad run.
- Second-price payment, strategic bidders, and agent entry.
- Swap the stochastic agents for real LLM agents on a small task set.
