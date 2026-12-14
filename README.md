# agent-economy

A small simulation of autonomous agents competing for work, built to answer one question:
can a market of competing agents outperform a centrally orchestrated swarm?

There are three parts. In a stochastic model of agents, the markets win. With 12 real
LLMs, the planner wins. Then five redesigns of the auction, the last of which beats the
planner. Python 3.12, standard library only.

## The auction that beats the planner

![The same 12 LLMs under the planner, the first auction and the final auction, at twice the arrival rate](docs/arc-race.gif)

The first auction lost because a bid cost more than it was worth. Asking a model for its
confidence costs a model call, and that confidence says almost nothing the coordinator's
own records do not: once task type and difficulty are known, stated confidence predicts
correctness with an AUC of 0.5 to 0.67 for most models. So the redesigns went looking for
a way to keep the auction and drop the call.

![Welfare of each auction design relative to the planner](docs/arc-ladder.png)

| design | vs planner (USD x1000 per task) | ahead in |
|---|---|---|
| v1  Lowest bid wins; each model states its confidence | -1.55 ± 0.12 | 0/60 |
| v2  Score bids by expected surplus instead of price | -2.03 ± 0.12 | 0/60 |
| v3  Coordinator pays the bid fees, so nobody goes bust bidding | -6.94 ± 0.15 | 0/60 |
| v4  Invite only the top-ranked agent to bid | -1.59 ± 0.06 | 0/60 |
| v5  No bid call: agents quote from their own track record | +0.07 ± 0.03 | 45/60 |
| v5 at 2x the arrival rate | +0.88 ± 0.10 | 60/60 |
| v5 at 3x the arrival rate | +1.15 ± 0.19 | 54/60 |

These are 60 replays that were not used while choosing the designs.

- v2 fixed who wins but not what bidding costs: bid calls were 46% of spend.
- v3 stopped the bankruptcies and made things far worse. With the coordinator paying,
  every idle model bids on every task and bid calls reach 66% of spend.
- v4 cut the bidders to one. What is left of the gap, 1.59, is the price of that one call.
- v5 removes the call. An agent's quote is its own average cost divided by its own pass
  rate on that kind of task, plus a margin that rises when it wins and falls when it
  loses. The coordinator takes the quote with the best expected surplus and rejects any
  quote above the task's budget. Payment is still only on success.

At the normal arrival rate v5 is ahead by 0.3%, which is real but small. Under load it is
ahead by 4.6% at 2x and 6.9% at 3x. The planner hands a waiting task to whichever idle
agent has positive expected value, including expensive models that usually fail; in the
auction those models cannot quote under the budget, so they sit out and the task waits
for an agent that can do it. Cost per completed task at 2x is 2.13 against 3.04.

A planner can copy that rule. Given the same reserve price it recovers about two thirds
of the gap at 2x (+0.59 against the auction's +0.88) and a third at 3x (+0.41 against
+1.15). With no private information on the table, any auction rule has a planner
equivalent. What the auction contributed here was the rule itself: prices produced a
reserve and a congestion signal that the planner did not have until it was given them.

```
python3 -m agent_economy.real.arc --seeds 60          # the table above
uv run --with pillow python -m viz.render_arc         # the chart and GIFs
```

## Real LLM agents: the planner wins

![12 real LLM agents replayed under a central planner, a lowest-price auction and a reputation-weighted auction](docs/real-race.gif)

Twelve models on [Venice](https://venice.ai), from Llama 3.2 3B to Claude Opus 5.5, each
bid on and attempted the same 180 tasks: 4,320 real calls for $8.57. The tasks are
generated arithmetic, program-tracing and string-manipulation problems with exact answers,
so the evaluator is a string compare. In the bid call a model sees the task and states its
confidence and expected token use without solving it. Its bid is its expected cost divided
by that confidence, plus a margin.

What a model answers does not depend on who assigned the task, so the three mechanisms are
replayed over the recorded calls: 100 replays of 2,000 tasks drawn from the 180, measured
after the first 20%. Costs are real dollars and durations are the measured latencies.

| metric | central | lowest_price | reputation |
|---|---|---|---|
| welfare per task (USD x1000) | 21.05 ± 0.04 | 19.44 ± 0.11 | 19.49 ± 0.10 |
| completed | 98.7% ± 0.1 | 91.5% ± 0.4 | 92.3% ± 0.5 |
| attempts per task | 1.16 | 1.49 ± 0.01 | 1.49 ± 0.01 |
| completion time, mean (s) | 13 | 318 ± 14 | 298 ± 19 |
| real cost per completed task (USD x1000) | 1.46 ± 0.02 | 1.15 ± 0.01 | 1.29 ± 0.11 |
| share of cost spent on bid calls | 0% | 41.8% ± 0.2 | 42.4% ± 0.3 |
| top agent share of revenue | 60.1% ± 0.7 | 68.2% ± 0.5 | 67.2% ± 0.6 |
| agents still solvent at the end | 12.0 | 5.9 ± 0.1 | 6.0 ± 0.1 |

The planner beat both auctions in 100 of 100 replays, by about 8% on welfare. It also beat
the best single model used alone (Claude Haiku 5.5, 20.80) and reached 94% of an oracle
that knows every outcome in advance (22.37).

![Stated confidence against actual accuracy for each of the 12 models](docs/real-calibration.png)

- The simulation assumed agents know their own odds. Real models do not. Eleven of the
  twelve stated a mean confidence between 0.84 and 0.98, while their accuracy ran from 3%
  to 99%. Llama 3.3 70B claimed 0.98 and was right 19% of the time. The one exception,
  Claude Haiku 5.5, was underconfident: 0.64 stated, 95% right.
- Overconfident weak models underbid, win, and fail, which is why the auctions need 1.49
  attempts per task against the planner's 1.16.
- Bidding is not free. Reading a task and answering the bid call cost 42% of everything
  the auctions spent.
- Those bid fees bankrupt the best models. Claude Opus 5.5 and Claude Sonnet 5.5, the two
  most accurate agents, went bust in all 10 replays checked: they pay to bid on every task
  and are undercut on almost all of them. Half the swarm is insolvent by the end, the
  survivors queue, and mean completion time is 318 seconds against 13.
- Reputation weighting again adds nothing measurable at baseline: +0.05 ± 0.08.

![Six bar charts comparing the three mechanisms on real LLM agents](docs/real-results.png)

The planner stayed ahead at baseline and in all 10 variants tried (25 replays each):

| variant | central | lowest_price | reputation |
|---|---|---|---|
| baseline | 21.05 | 19.44 | 19.49 |
| bid calls cost nothing | 21.05 | 19.25 | 20.10 |
| bidders rescale confidence by their own track record | 21.05 | 19.15 | 19.04 |
| both of the above | 21.05 | 19.76 | 20.35 |
| 10x starting capital | 21.05 | 15.41 | 16.35 |
| auction closes after 3s instead of 10s | 21.05 | 20.34 | 20.36 |
| auction closes after 30s | 21.05 | 18.73 | 18.69 |
| task budgets x0.25 | 4.72 | 3.66 | 3.66 |
| task budgets x4 | 88.13 | 75.85 | 80.88 |
| arrival rate x0.4 | 21.86 | 20.69 | 20.85 |
| arrival rate x2 | 18.98 | 13.80 | 13.81 |

More capital makes the auctions worse here, the opposite of the simulation, because it
keeps overconfident models bidding for longer. The closest the market gets is 3% behind,
with free bids and bidders that correct their confidence from their own results.

Caveats for this experiment:

- The allocation is a replay, not a live market. There is one recorded bid and one
  recorded answer per model per task, so a retry goes to a different model.
- Output was capped at 1,200 tokens for a bid and 3,000 for an answer, for every model.
  DeepSeek V4 Flash spent its bid on hidden reasoning and returned no usable bid for 106
  of 180 tasks; Gemini 3.8 Flash hit the answer cap on 111.
- Latencies were measured while the collector was running six calls per model at once.
- The tasks are synthetic puzzles. Confidence may be better calibrated on other work.
- The bidding rule is fixed. A model that set its own price might behave differently.

```
python3 -m agent_economy.real.collect --tasks 180 --limit-usd 40   # needs VENICE_API_KEY
python3 -m agent_economy.real.replay --seeds 100                    # reads real/calls.jsonl
uv run --with pillow python -m viz.render_real
```

`real/calls.jsonl` holds every recorded call, so the replay runs without a key.

![Central planner on real agents](docs/real-central.gif)

![Lowest-price auction on real agents](docs/real-lowest_price.gif)

![Reputation-weighted auction on real agents](docs/real-reputation.gif)

## Simulated agents: the markets win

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

![Central planner replay](docs/central.gif)

![Lowest-price auction replay](docs/lowest_price.gif)

![Reputation-weighted auction replay](docs/reputation.gif)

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
- A live market where the models set their own prices, on tasks that are not puzzles.
