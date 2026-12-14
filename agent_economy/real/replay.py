"""Replay the three mechanisms over a recorded matrix of real model calls.

Every confidence report, answer, token count, dollar cost and latency comes from a real call
(see collect.py). What a model says and whether it is right does not depend on who assigned
the task, so the mechanisms can be compared offline on identical inputs: the only thing that
changes between them is which agent gets which task.

Usage: python3 -m agent_economy.real.replay --seeds 200
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from dataclasses import dataclass, replace
from pathlib import Path

from .tasks import TYPES, make_tasks

MECHANISMS = ('central', 'lowest_price', 'reputation')
BANDS = 3


@dataclass(frozen=True)
class Cfg:
    stream: int = 2000  # tasks per replay, drawn with replacement from the recorded tasks
    load: float = 0.25  # arrival rate as a fraction of the swarm's total service rate
    base_budget: float = 0.02  # USD; a task's budget is base_budget * (0.25 + difficulty)
    value_multiple: float = 1.5
    central_fee: float = 0.10
    rep_alpha: float = 2.0
    max_attempts: int = 3
    max_wait: float = 600.0  # seconds an open task waits before it expires
    capital_budgets: float = 10.0  # starting capital, in mean task budgets
    charge_bids: bool = True  # count the cost and latency of the bid calls themselves
    bid_deadline: float = 10.0  # seconds the auction stays open; later bids are paid for but ignored
    recalibrate: bool = False  # bidders rescale their stated confidence by their own track record
    # Options for the redesigned auction (mechanism 'surplus').
    shortlist: int = 0  # invite only the k agents the coordinator's records rank highest; 0 invites all
    coordinator_pays_bids: bool = False  # bid calls are paid by the coordinator, not out of agent capital
    relative_confidence: bool = True  # read a bid's confidence relative to that agent's usual confidence
    planner_hurdle: float = 0.0  # planner holds a task unless expected value is this multiple of cost
    batch_clear: bool = False  # match all open tasks and idle agents together, best pairing first
    margin_up: float = 1.05  # how fast a winning agent raises its margin
    standing_bids: bool = False  # agents quote from their own track record; no model call to bid


@dataclass
class Cell:
    confidence: float | None
    est_tokens: int | None
    bid_usd: float
    bid_s: float
    correct: bool
    usd: float
    seconds: float
    tokens_in: int


@dataclass
class Matrix:
    agents: list[str]
    tasks: list  # RealTask
    cells: list[list[Cell]]  # [agent][task]
    prices: dict[str, list[float]]


def load(calls_path: str = 'real/calls.jsonl', prices_path: str = 'real/prices.json') -> Matrix:
    rows = [json.loads(line) for line in Path(calls_path).read_text().splitlines()]
    rows = [r for r in rows if not r['error']]
    agents = sorted({r['agent'] for r in rows})
    n_tasks = max(r['task'] for r in rows) + 1
    tasks = make_tasks(n_tasks)
    bids = {(r['agent'], r['task']): r for r in rows if r['kind'] == 'bid'}
    solves = {(r['agent'], r['task']): r for r in rows if r['kind'] == 'solve'}
    cells = []
    for a in agents:
        row = []
        for t in range(n_tasks):
            b, s = bids.get((a, t)), solves.get((a, t))
            row.append(
                Cell(
                    confidence=b.get('confidence') if b else None,
                    est_tokens=b.get('est_tokens') if b else None,
                    bid_usd=b['usd'] if b else 0.0,
                    bid_s=b['seconds'] if b else 0.0,
                    correct=bool(s and s['correct']),
                    usd=s['usd'] if s else 0.0,
                    seconds=s['seconds'] if s else 1.0,
                    tokens_in=s['in'] if s else 0,
                )
            )
        cells.append(row)
    prices = json.loads(Path(prices_path).read_text())
    return Matrix(agents, tasks, cells, prices)


def band(difficulty: float) -> int:
    return min(BANDS - 1, int(difficulty * BANDS))


class Ledger:
    """Pass rates per agent per (type, difficulty band) and mean cost per agent per type."""

    def __init__(self, n_agents: int):
        cells = len(TYPES) * BANDS
        self.passed = [[0] * cells for _ in range(n_agents)]
        self.tried = [[0] * cells for _ in range(n_agents)]
        self.cost = [[0.0] * len(TYPES) for _ in range(n_agents)]
        self.jobs = [[0] * len(TYPES) for _ in range(n_agents)]

    def record(self, agent: int, cell: int, kind: int, ok: bool, usd: float) -> None:
        self.passed[agent][cell] += ok
        self.tried[agent][cell] += 1
        self.cost[agent][kind] += usd
        self.jobs[agent][kind] += 1

    def pass_rate(self, agent: int, cell: int) -> float:
        return (1.0 + self.passed[agent][cell]) / (2.0 + self.tried[agent][cell])

    def mean_cost(self, agent: int, kind: int, prior: float) -> float:
        return (prior + self.cost[agent][kind]) / (1.0 + self.jobs[agent][kind])


@dataclass
class Job:
    slot: int  # index into the stream
    agent: int
    price: float
    finish: float


def simulate(mechanism: str, m: Matrix, cfg: Cfg, seed: int, trace: list | None = None) -> dict:
    """Replay one mechanism. If `trace` is a list, a per-second snapshot is appended to it."""
    rng = random.Random(f'replay-{seed}')
    n_agents, kinds = len(m.agents), {t: i for i, t in enumerate(TYPES)}
    mean_seconds = [statistics.fmean(c.seconds for c in row) for row in m.cells]
    rate = cfg.load * sum(1.0 / s for s in mean_seconds)
    picks = [rng.randrange(len(m.tasks)) for _ in range(cfg.stream)]
    arrivals, now = [], 0.0
    for _ in picks:
        now += rng.expovariate(rate)
        arrivals.append(now)
    budget = [cfg.base_budget * (0.25 + m.tasks[t].difficulty) for t in picks]
    capital0 = cfg.capital_budgets * cfg.base_budget * 0.75

    ledger = Ledger(n_agents)
    capital = [capital0] * n_agents
    margin = [0.2] * n_agents
    correction = [1.0] * n_agents  # each agent's running ratio of actual to self-estimated cost
    claimed = [0.0] * n_agents  # sum of stated confidence over the jobs each agent has finished
    conf_sum = [0.0] * n_agents  # stated confidence over every bid the coordinator has seen
    conf_n = [0] * n_agents
    passes = [0] * n_agents
    busy_until = [0.0] * n_agents
    busy_from = [0.0] * n_agents
    n_done = n_expired = n_abandoned = 0
    welfare = 0.0
    alive = [True] * n_agents
    revenue = [0.0] * n_agents
    wins = [0] * n_agents
    # Per task instance.
    attempts = [0] * cfg.stream
    failed_by: list[set] = [set() for _ in range(cfg.stream)]
    has_bid: list[set] = [set() for _ in range(cfg.stream)]
    done_at: list[float | None] = [None] * cfg.stream
    state = ['open'] * cfg.stream  # open, running, done, abandoned, expired
    burn = [0.0] * cfg.stream  # resources burned on the task, bid calls included
    spent = [0.0] * cfg.stream
    bid_burn = 0.0

    queue: list[int] = []
    jobs: list[Job] = []
    next_arrival = 0
    clock, step = 0.0, 1.0
    horizon = arrivals[-1] + cfg.max_wait + 600

    def est_cost(a: int, cell: Cell) -> float:
        p_in, p_out = m.prices[m.agents[a]]
        return (cell.tokens_in * p_in + (cell.est_tokens or 1000) * p_out) / 1e6 * correction[a]

    while clock < horizon and (next_arrival < cfg.stream or queue or jobs):
        # Settle finished jobs.
        running = []
        flashes = []
        for job in jobs:
            if job.finish > clock:
                running.append(job)
                continue
            s, a = job.slot, job.agent
            task = m.tasks[picks[s]]
            cell = m.cells[a][picks[s]]
            ledger.record(a, kinds[task.type] * BANDS + band(task.difficulty), kinds[task.type], cell.correct, cell.usd)
            claimed[a] += cell.confidence or 0.0
            passes[a] += cell.correct
            correction[a] = 0.8 * correction[a] + 0.2 * min(5.0, cell.usd / max(1e-9, est_cost(a, cell) / correction[a]))
            pay = cell.usd * (1 + cfg.central_fee) if mechanism == 'central' else (job.price if cell.correct else 0.0)
            capital[a] += pay - cell.usd
            revenue[a] += pay
            if capital[a] < 0:
                alive[a] = False
            burn[s] += cell.usd
            spent[s] += pay
            flashes.append([a, int(cell.correct)])
            welfare += budget[s] * cfg.value_multiple * cell.correct - cell.usd
            attempts[s] += 1
            if cell.correct:
                state[s], done_at[s] = 'done', clock
                n_done += 1
            elif attempts[s] >= cfg.max_attempts:
                state[s] = 'abandoned'
                n_abandoned += 1
            else:
                state[s] = 'open'
                failed_by[s].add(a)
                queue.insert(0, s)
        jobs = running

        while next_arrival < cfg.stream and arrivals[next_arrival] <= clock:
            queue.append(next_arrival)
            next_arrival += 1

        batched = cfg.batch_clear and (mechanism == 'central' or (mechanism == 'surplus' and cfg.standing_bids))
        if batched:
            still_open = []
            for s in queue:
                if clock - arrivals[s] > cfg.max_wait:
                    state[s] = 'expired'
                    n_expired += 1
                else:
                    still_open.append(s)
            queue = still_open
            idle = [a for a in range(n_agents) if alive[a] and busy_until[a] <= clock]
            pairs, quoted = [], set()
            for s in queue if idle else ():
                task = m.tasks[picks[s]]
                kind = kinds[task.type]
                cell_id = kind * BANDS + band(task.difficulty)
                value = budget[s] * cfg.value_multiple
                for a in idle:
                    if a in failed_by[s]:
                        continue
                    p_in, p_out = m.prices[m.agents[a]]
                    cost = ledger.mean_cost(a, kind, (300 * p_in + 1000 * p_out) / 1e6)
                    p = ledger.pass_rate(a, cell_id)
                    if mechanism == 'central':
                        score = p * value - cost * (1 + cfg.central_fee)
                        if score > 0 and p * value >= cfg.planner_hurdle * cost:
                            pairs.append((score, s, a, 0.0))
                        continue
                    if capital[a] < cost:
                        continue
                    quoted.add(a)
                    ask = cost / max(0.01, p) * (1 + margin[a])
                    if ask <= budget[s] and p * (value - ask) > 0:
                        pairs.append((p * (value - ask), s, a, ask))
            pairs.sort(key=lambda pair: -pair[0])
            used_agents, used_tasks = set(), set()
            for _, s, a, ask in pairs:
                if a in used_agents or s in used_tasks:
                    continue
                used_agents.add(a)
                used_tasks.add(s)
                busy_from[a] = clock
                busy_until[a] = clock + m.cells[a][picks[s]].seconds
                wins[a] += 1
                state[s] = 'running'
                jobs.append(Job(s, a, ask, busy_until[a]))
            for a in quoted:  # the price of a busy agent's time rises, an idle one's falls
                margin[a] = min(3.0, margin[a] * cfg.margin_up + 0.005) if a in used_agents else max(0.0, margin[a] * 0.97)
            queue = [s for s in queue if s not in used_tasks]

        waiting = []
        for s in () if batched else queue:
            if clock - arrivals[s] > cfg.max_wait:
                state[s] = 'expired'
                n_expired += 1
                continue
            task = m.tasks[picks[s]]
            kind = kinds[task.type]
            cell_id = kind * BANDS + band(task.difficulty)
            value = budget[s] * cfg.value_multiple
            idle = [a for a in range(n_agents) if alive[a] and busy_until[a] <= clock and a not in failed_by[s]]
            if not idle:
                waiting.append(s)
                continue
            winner, price, wait = None, 0.0, 0.0

            def net(a: int) -> float:
                p_in, p_out = m.prices[m.agents[a]]
                prior = (300 * p_in + 1000 * p_out) / 1e6  # public token prices, typical task size
                return ledger.pass_rate(a, cell_id) * value - ledger.mean_cost(a, kind, prior) * (1 + cfg.central_fee)

            if mechanism == 'central':
                def clears(a: int) -> bool:
                    p_in, p_out = m.prices[m.agents[a]]
                    cost = ledger.mean_cost(a, kind, (300 * p_in + 1000 * p_out) / 1e6)
                    return ledger.pass_rate(a, cell_id) * value >= cfg.planner_hurdle * cost

                eligible = [a for a in idle if clears(a)]
                if eligible:
                    best = max(eligible, key=net)
                    if net(best) > 0:
                        winner = best
            else:
                bids = []
                invited = idle
                if mechanism == 'surplus' and cfg.shortlist:
                    invited = sorted(idle, key=net, reverse=True)[: cfg.shortlist]
                for a in invited:
                    cell = m.cells[a][picks[s]]
                    if mechanism == 'surplus' and cfg.standing_bids:
                        # A quote from the agent's own record of costs and passes. Free and instant.
                        p_in, p_out = m.prices[m.agents[a]]
                        cost = ledger.mean_cost(a, kind, (300 * p_in + 1000 * p_out) / 1e6)
                        ask = cost / max(0.01, ledger.pass_rate(a, cell_id)) * (1 + margin[a])
                        if capital[a] >= cost and ask <= budget[s]:
                            bids.append((a, ask))
                        elif capital[a] >= cost:
                            margin[a] = max(0.0, margin[a] * 0.97)
                        continue
                    if a not in has_bid[s]:  # reading the task and answering the bid call costs real money
                        has_bid[s].add(a)
                        if cell.confidence is not None:
                            conf_sum[a] += cell.confidence
                            conf_n[a] += 1
                        if cfg.charge_bids:
                            if not (mechanism == 'surplus' and cfg.coordinator_pays_bids):
                                capital[a] -= cell.bid_usd
                            burn[s] += cell.bid_usd
                            bid_burn += cell.bid_usd
                            welfare -= cell.bid_usd
                            wait = max(wait, min(cfg.bid_deadline, cell.bid_s))
                            if capital[a] < 0:
                                alive[a] = False
                                continue
                            if cell.bid_s > cfg.bid_deadline:
                                continue  # missed the auction
                    if cell.confidence is None:
                        continue  # no usable bid came back
                    cost = est_cost(a, cell)
                    if capital[a] < cost:
                        continue
                    confidence = cell.confidence
                    if cfg.recalibrate:  # passes delivered per unit of confidence claimed so far
                        confidence = min(1.0, confidence * (1.0 + passes[a]) / (1.0 + claimed[a]))
                    breakeven = cost / max(0.01, confidence)
                    if breakeven > budget[s]:
                        continue
                    ask = breakeven * (1 + margin[a])
                    if ask > budget[s]:
                        margin[a] = max(0.0, margin[a] * 0.97)
                        continue
                    bids.append((a, ask))
                if bids and mechanism == 'surplus':
                    # Score each bid by the coordinator's expected surplus. The chance of a pass comes from the
                    # coordinator's own records, nudged by how confident this agent is compared with its usual.
                    def surplus(ab: tuple) -> float:
                        a, ask = ab
                        p = ledger.pass_rate(a, cell_id)
                        if cfg.relative_confidence and not cfg.standing_bids and conf_n[a]:
                            p = min(1.0, p * m.cells[a][picks[s]].confidence / (conf_sum[a] / conf_n[a]))
                        return p * (value - ask)

                    best_bid = max(bids, key=surplus)
                    if surplus(best_bid) > 0:
                        winner, price = best_bid
                    else:
                        bids = []
                    for a, _ in bids:
                        margin[a] = min(3.0, margin[a] * 1.05 + 0.005) if a == winner else max(0.0, margin[a] * 0.97)
                elif bids:
                    if mechanism == 'lowest_price':
                        winner, price = min(bids, key=lambda ab: ab[1])
                    else:
                        winner, price = max(bids, key=lambda ab: ledger.pass_rate(ab[0], cell_id) ** cfg.rep_alpha / ab[1])
                    for a, _ in bids:
                        margin[a] = min(3.0, margin[a] * 1.05 + 0.005) if a == winner else max(0.0, margin[a] * 0.97)
            if winner is None:
                waiting.append(s)
                continue
            cell = m.cells[winner][picks[s]]
            busy_from[winner] = clock
            busy_until[winner] = clock + wait + cell.seconds
            wins[winner] += 1
            state[s] = 'running'
            jobs.append(Job(s, winner, price, busy_until[winner]))
        if not batched:
            queue = waiting
        if trace is not None:
            trace.append(
                {
                    'a': [
                        [
                            2 if not alive[a] else int(busy_until[a] > clock),
                            round((clock - busy_from[a]) / max(1.0, busy_until[a] - busy_from[a]), 2) if busy_until[a] > clock else 0,
                            round(capital[a], 5),
                            wins[a],
                        ]
                        for a in range(n_agents)
                    ],
                    'q': [m.tasks[picks[s]].difficulty for s in queue],
                    'f': flashes,
                    'c': [n_done, n_expired, n_abandoned, round(welfare, 5)],
                }
            )
        clock += step

    lo, hi = int(cfg.stream * 0.2), int(cfg.stream * 0.9)
    measured = range(lo, hi)
    n = len(measured)
    done = [s for s in measured if state[s] == 'done']
    nd = max(1, len(done))
    times = sorted(done_at[s] - arrivals[s] for s in done)
    total_burn = sum(burn[s] for s in measured)
    total_spend = sum(spent[s] for s in measured)
    delivered = sum(budget[s] * cfg.value_multiple for s in done)
    hard = [s for s in measured if band(m.tasks[picks[s]].difficulty) == BANDS - 1]
    total_rev = max(1e-12, sum(revenue))
    xs = sorted(revenue)
    gini = sum((2 * (i + 1) - n_agents - 1) * x for i, x in enumerate(xs)) / (n_agents * total_rev)
    return {
        'completion_rate': len(done) / n,
        'completion_hard': sum(state[s] == 'done' for s in hard) / max(1, len(hard)),
        'abandon_rate': sum(state[s] == 'abandoned' for s in measured) / n,
        'expire_rate': sum(state[s] == 'expired' for s in measured) / n,
        'attempts': sum(attempts[s] for s in measured) / n,
        'time_mean': statistics.fmean(times) if times else float('nan'),
        'time_p90': times[min(len(times) - 1, int(0.9 * len(times)))] if times else float('nan'),
        'burn_per_done': total_burn / nd,
        'spend_per_done': total_spend / nd,
        'welfare_per_task': (delivered - total_burn) / n,
        'surplus_per_task': (delivered - total_spend) / n,
        'bid_share_of_burn': bid_burn / max(1e-12, sum(burn)),
        'revenue_gini': gini,
        'top1_revenue_share': max(revenue) / total_rev,
        'survivors': sum(alive),
        'wins': wins,
    }


def baselines(m: Matrix, cfg: Cfg) -> dict:
    """Capacity-free reference points: each agent alone, and an oracle that knows every outcome."""
    out = {}
    n = len(m.tasks)
    value = [cfg.base_budget * (0.25 + t.difficulty) * cfg.value_multiple for t in m.tasks]
    for a, name in enumerate(m.agents):
        row = m.cells[a]
        out[name] = {
            'accuracy': sum(c.correct for c in row) / n,
            'welfare_per_task': sum(value[t] * row[t].correct - row[t].usd for t in range(n)) / n,
            'usd_per_task': sum(c.usd for c in row) / n,
            'seconds': statistics.fmean(c.seconds for c in row),
        }
    oracle = 0.0
    for t in range(n):
        oracle += max(0.0, max(value[t] * m.cells[a][t].correct - m.cells[a][t].usd for a in range(len(m.agents))))
    out['oracle'] = {'welfare_per_task': oracle / n}
    return out


def calibration(m: Matrix) -> dict:
    """How well each agent's stated confidence tracks whether it was actually right."""
    out = {}
    for a, name in enumerate(m.agents):
        pairs = [(c.confidence, c.correct) for c in m.cells[a] if c.confidence is not None]
        if not pairs:
            out[name] = {'bids': 0}
            continue
        right = [c for c, ok in pairs if ok]
        wrong = [c for c, ok in pairs if not ok]
        auc = None
        if right and wrong:
            auc = sum((r > w) + 0.5 * (r == w) for r in right for w in wrong) / (len(right) * len(wrong))
        out[name] = {
            'bids': len(pairs),
            'mean_confidence': statistics.fmean(c for c, _ in pairs),
            'accuracy': sum(ok for _, ok in pairs) / len(pairs),
            'auc': auc,
        }
    return out


METRICS = [
    ('welfare_per_task', 'welfare per task (USD x1000)', 1000, '{:.2f}'),
    ('surplus_per_task', 'coordinator surplus per task (USD x1000)', 1000, '{:.2f}'),
    ('completion_rate', 'completed', 100, '{:.1f}%'),
    ('completion_hard', 'completed, hard third', 100, '{:.1f}%'),
    ('abandon_rate', 'abandoned after 3 failed attempts', 100, '{:.1f}%'),
    ('expire_rate', 'expired with no taker', 100, '{:.1f}%'),
    ('attempts', 'attempts per task', 1, '{:.2f}'),
    ('time_mean', 'completion time, mean (s)', 1, '{:.0f}'),
    ('burn_per_done', 'real cost per completed task (USD x1000)', 1000, '{:.2f}'),
    ('bid_share_of_burn', 'share of cost spent on bid calls', 100, '{:.1f}%'),
    ('revenue_gini', 'revenue Gini across agents', 1, '{:.3f}'),
    ('top1_revenue_share', 'top agent share of revenue', 100, '{:.1f}%'),
    ('survivors', 'agents still solvent at the end', 1, '{:.1f}'),
]


def mean_ci(xs: list[float]) -> tuple[float, float]:
    xs = [x for x in xs if not math.isnan(x)]
    mean = statistics.fmean(xs)
    return mean, (1.96 * statistics.stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else 0.0)


def run(m: Matrix, cfg: Cfg, seeds: int) -> dict:
    return {mech: [simulate(mech, m, cfg, s) for s in range(seeds)] for mech in MECHANISMS}


def table(results: dict) -> str:
    lines = ['| metric | ' + ' | '.join(MECHANISMS) + ' |', '|---|' + '---|' * len(MECHANISMS)]
    for key, label, scale, fmt in METRICS:
        cells = []
        for mech in MECHANISMS:
            mean, half = mean_ci([r[key] * scale for r in results[mech]])
            cells.append(f'{fmt.format(mean)} ± {fmt.format(half).rstrip("%")}')
        lines.append(f'| {label} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def paired(results: dict, key: str = 'welfare_per_task') -> str:
    out = []
    seeds = len(results['central'])
    for a, b in (('lowest_price', 'central'), ('reputation', 'central'), ('reputation', 'lowest_price')):
        mean, half = mean_ci([(x[key] - y[key]) * 1000 for x, y in zip(results[a], results[b])])
        wins = sum(x[key] > y[key] for x, y in zip(results[a], results[b]))
        out.append(f'  {a} - {b}: {mean:+.2f} ± {half:.2f}  ({a} ahead in {wins}/{seeds} replays)')
    return '\n'.join(out)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--seeds', type=int, default=100)
    parser.add_argument('--calls', default='real/calls.jsonl')
    parser.add_argument('--json', default='real/results.json')
    args = parser.parse_args()
    m = load(args.calls)
    cfg = Cfg()

    print(f'{len(m.agents)} agents, {len(m.tasks)} recorded tasks, {args.seeds} replays of {cfg.stream} tasks each\n')
    print('## Agents alone (no queueing), and how well they know themselves\n')
    base, cal = baselines(m, cfg), calibration(m)
    print('| agent | accuracy | stated confidence | confidence AUC | USD per task x1000 | seconds | welfare alone x1000 |')
    print('|---|---|---|---|---|---|---|')
    for name in sorted(m.agents, key=lambda a: -base[a]['welfare_per_task']):
        b, c = base[name], cal[name]
        auc = f'{c["auc"]:.2f}' if c.get('auc') is not None else 'n/a'
        conf = f'{c["mean_confidence"]:.2f}' if c.get('bids') else 'n/a'
        print(f'| {name} | {b["accuracy"]:.0%} | {conf} | {auc} | {b["usd_per_task"] * 1000:.2f} | {b["seconds"]:.0f} | {b["welfare_per_task"] * 1000:.2f} |')
    print(f'\nOracle (cheapest correct agent for every task, no queueing): {base["oracle"]["welfare_per_task"] * 1000:.2f}\n')

    variants = {
        'baseline': cfg,
        'free_bids': replace(cfg, charge_bids=False),
        'budget_x0.25': replace(cfg, base_budget=cfg.base_budget / 4),
        'budget_x4': replace(cfg, base_budget=cfg.base_budget * 4),
        'capital_x10': replace(cfg, capital_budgets=cfg.capital_budgets * 10),
        'recalibrated_bidders': replace(cfg, recalibrate=True),
        'recalibrated_free_bids': replace(cfg, recalibrate=True, charge_bids=False),
        'bid_deadline_3s': replace(cfg, bid_deadline=3.0),
        'bid_deadline_30s': replace(cfg, bid_deadline=30.0),
        'load_0.5': replace(cfg, load=0.5),
        'load_0.1': replace(cfg, load=0.1),
    }
    dump = {'baselines': base, 'calibration': cal, 'agents': m.agents, 'variants': {}}
    for name, variant in variants.items():
        results = run(m, variant, args.seeds if name == 'baseline' else max(10, args.seeds // 4))
        dump['variants'][name] = results
        if name == 'baseline':
            print('## Baseline\n')
            print(table(results))
            print('\nPaired welfare differences, USD x1000 per task (95% CI):')
            print(paired(results))
            print('\n## Variants (welfare per task, USD x1000)\n')
            print('| variant | ' + ' | '.join(MECHANISMS) + ' | bid share of cost (lowest_price) |')
            print('|---|---|---|---|---|')
        w = [f'{mean_ci([r["welfare_per_task"] * 1000 for r in results[mech]])[0]:.2f}' for mech in MECHANISMS]
        share = mean_ci([r['bid_share_of_burn'] * 100 for r in results['lowest_price']])[0]
        print(f'| {name} | ' + ' | '.join(w) + f' | {share:.0f}% |')
    Path(args.json).write_text(json.dumps(dump, separators=(',', ':')))


if __name__ == '__main__':
    main()
