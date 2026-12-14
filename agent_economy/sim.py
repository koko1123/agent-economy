"""Agent economy in miniature: agents compete for tasks under three allocation mechanisms.

Everything here is a stochastic model, not real LLM agents. The model is tick-based:

1. Jobs that finish this tick are scored by a noisy evaluator and settled.
2. New tasks arrive (Poisson).
3. The mechanism matches open tasks (FIFO) to idle agents.

The same agent population and the same task stream are replayed under each mechanism, so
differences between mechanisms are not sampling noise in the inputs.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field

TASK_TYPES = 3
BUCKETS = 3  # difficulty bands the coordinator keeps separate track records for
MECHANISMS = ('central', 'lowest_price', 'reputation')


@dataclass(frozen=True)
class Config:
    n_agents: int = 12
    ticks: int = 3000
    warmup: int = 500  # tasks arriving before this tick are simulated but not measured
    tail: int = 200  # tasks arriving in the last `tail` ticks are not measured (censoring)
    arrival_rate: float = 1.0  # mean new tasks per tick
    eval_noise: float = 0.15  # sd of evaluator error on a 0..1 quality score
    accept_threshold: float = 0.5
    max_attempts: int = 3
    max_wait: int = 100  # an open task nobody has taken expires this many ticks after arrival
    overconfidence_sd: float = 1.0  # sd of each agent's logit bias on its own success odds
    start_capital: float = 50.0
    value_multiple: float = 1.5  # task value to the coordinator, as a multiple of its budget
    central_fee: float = 0.10  # central pays real cost plus this fee, pass or fail
    rep_alpha: float = 2.0  # exponent on reputation when trading it off against price
    ucb_c: float = 0.0  # extra exploration bonus for the central planner (0 scored best for it)
    quality_sharpness: float = 6.0
    work_scale: float = 10.0


@dataclass
class Agent:
    id: int
    skill: list[float]  # hidden, one per task type
    unit_cost: float  # hidden real cost per unit of work
    speed: float
    bias: float  # >0 means overconfident
    capital: float
    margin: float = 0.2
    busy_from: int = 0
    busy_until: int = 0
    alive: bool = True
    revenue: float = 0.0
    profit: float = 0.0
    wins: int = 0


@dataclass
class Task:
    id: int
    type: int
    difficulty: float
    work: float
    budget: float
    value: float
    arrival: int
    attempts: int = 0
    spent: float = 0.0  # what the coordinator has paid for this task so far
    real_cost: float = 0.0  # resources actually burned on it, including failed attempts
    done_at: int | None = None
    quality: float = 0.0
    abandoned: bool = False
    expired: bool = False

    @property
    def cell(self) -> int:
        return self.type * BUCKETS + min(BUCKETS - 1, int(self.difficulty * BUCKETS))


@dataclass
class Job:
    task: Task
    agent: Agent
    price: float
    finish: int


@dataclass
class Ledger:
    """What the coordinator learns from the evaluator. Shared by all mechanisms.

    Track records are kept per agent per cell, a cell being (task type, difficulty band).
    """

    n_agents: int
    score_sum: list[list[float]] = field(default_factory=list)
    score_n: list[list[int]] = field(default_factory=list)
    pass_n: list[list[int]] = field(default_factory=list)
    cost_sum: list[float] = field(default_factory=list)
    work_sum: list[float] = field(default_factory=list)
    total_jobs: int = 0

    def __post_init__(self) -> None:
        cells = TASK_TYPES * BUCKETS
        self.score_sum = [[0.0] * cells for _ in range(self.n_agents)]
        self.score_n = [[0] * cells for _ in range(self.n_agents)]
        self.pass_n = [[0] * cells for _ in range(self.n_agents)]
        self.cost_sum = [0.0] * self.n_agents
        self.work_sum = [0.0] * self.n_agents

    def record(self, agent: int, cell: int, score: float, accepted: bool, cost: float, work: float) -> None:
        self.score_sum[agent][cell] += min(1.0, max(0.0, score))
        self.score_n[agent][cell] += 1
        self.pass_n[agent][cell] += accepted
        self.cost_sum[agent] += cost
        self.work_sum[agent] += work
        self.total_jobs += 1

    def reputation(self, agent: int, cell: int) -> float:
        # Mean evaluator score, shrunk toward 0.5 with a prior worth two observations.
        return (1.0 + self.score_sum[agent][cell]) / (2.0 + self.score_n[agent][cell])

    def pass_ucb(self, agent: int, cell: int, c: float) -> float:
        # Optimistic estimate of the pass rate, so untried agents get explored.
        n = self.score_n[agent][cell]
        mean = (1.0 + self.pass_n[agent][cell]) / (2.0 + n)
        return min(1.0, mean + c / math.sqrt(n + 1))

    def unit_cost(self, agent: int) -> float:
        # Observed cost per unit of work, with a prior of 1.0 worth five units of work.
        return (5.0 + self.cost_sum[agent]) / (5.0 + self.work_sum[agent])


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def make_agents(cfg: Config, rng: random.Random) -> list[Agent]:
    agents = []
    for i in range(cfg.n_agents):
        base = rng.uniform(0.3, 0.8)
        skill = [min(0.95, max(0.05, base + rng.gauss(0, 0.15))) for _ in range(TASK_TYPES)]
        # Better agents cost more on average, which is what makes price alone a bad signal.
        unit_cost = max(0.2, 0.4 + 1.2 * base + rng.gauss(0, 0.1))
        agents.append(
            Agent(
                id=i,
                skill=skill,
                unit_cost=unit_cost,
                speed=rng.uniform(0.6, 1.6),
                bias=rng.gauss(0, cfg.overconfidence_sd),
                capital=cfg.start_capital,
            )
        )
    return agents


def poisson(lam: float, rng: random.Random) -> int:
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def make_tasks(cfg: Config, rng: random.Random) -> list[list[Task]]:
    """Task arrivals per tick."""
    stream, next_id = [], 0
    for tick in range(cfg.ticks):
        arrivals = []
        for _ in range(poisson(cfg.arrival_rate, rng)):
            difficulty = rng.uniform(0.1, 0.9)
            work = cfg.work_scale * difficulty
            budget = work * rng.uniform(2.0, 3.0)
            arrivals.append(
                Task(
                    id=next_id,
                    type=rng.randrange(TASK_TYPES),
                    difficulty=difficulty,
                    work=work,
                    budget=budget,
                    value=budget * cfg.value_multiple,
                    arrival=tick,
                )
            )
            next_id += 1
        stream.append(arrivals)
    return stream


def confidence(agent: Agent, task: Task, cfg: Config) -> float:
    """The agent's own estimate of passing evaluation: the truth, distorted by its bias."""
    p_true = phi(cfg.quality_sharpness * (agent.skill[task.type] - task.difficulty))
    p_true = min(0.99, max(0.01, p_true))
    return sigmoid(math.log(p_true / (1.0 - p_true)) + agent.bias)


def make_bid(agent: Agent, task: Task, cfg: Config) -> float | None:
    """Price at which the agent expects to break even when paid only on success, plus margin."""
    expected_cost = agent.unit_cost * task.work
    if agent.capital < expected_cost:
        return None  # cannot front the cost of the work
    breakeven = expected_cost / confidence(agent, task, cfg)
    if breakeven > task.budget:
        return None  # not worth doing at any price the coordinator will pay
    price = breakeven * (1.0 + agent.margin)
    if price > task.budget:
        # Priced itself out on margin alone: treat as a lost bid and come down.
        agent.margin = max(0.0, agent.margin * 0.97)
        return None
    return price


def select(mechanism: str, task: Task, idle: list[Agent], ledger: Ledger, cfg: Config) -> tuple[Agent, float] | None:
    """Pick a winner among idle agents. Returns (agent, agreed price); price is 0 for central."""
    if not idle:
        return None
    if mechanism == 'central':
        # The planner has no bids. It works from its own learned pass rates and costs, picks
        # the agent with the best expected net value, and holds the task if none is positive.
        def net(a: Agent) -> float:
            cost = ledger.unit_cost(a.id) * task.work * (1.0 + cfg.central_fee)
            return ledger.pass_ucb(a.id, task.cell, cfg.ucb_c) * task.value - cost

        best = max(idle, key=net)
        return (best, 0.0) if net(best) > 0 else None

    bids = [(a, b) for a in idle if (b := make_bid(a, task, cfg)) is not None]
    if not bids:
        return None
    if mechanism == 'lowest_price':
        winner = min(bids, key=lambda ab: ab[1])
    elif mechanism == 'reputation':
        winner = max(bids, key=lambda ab: ledger.reputation(ab[0].id, task.cell) ** cfg.rep_alpha / ab[1])
    else:
        raise ValueError(f'unknown mechanism: {mechanism}')
    for agent, _ in bids:  # crude price discovery: winners push margins up, losers cut
        if agent is winner[0]:
            agent.margin = min(3.0, agent.margin * 1.05 + 0.005)
        else:
            agent.margin = max(0.0, agent.margin * 0.97)
    return winner


def simulate(mechanism: str, cfg: Config, seed: int, trace: list | None = None) -> dict:
    """Run one mechanism. If `trace` is a list, a per-tick snapshot is appended to it."""
    agents = make_agents(cfg, random.Random(f'agents-{seed}'))
    stream = make_tasks(cfg, random.Random(f'tasks-{seed}'))
    rng = random.Random(f'outcomes-{seed}')
    ledger = Ledger(cfg.n_agents)
    queue: list[Task] = []
    jobs: list[Job] = []
    all_tasks: list[Task] = []
    done = expired = abandoned = 0
    welfare = 0.0

    for tick in range(cfg.ticks):
        still_running = []
        flashes = []
        for job in jobs:
            if job.finish > tick:
                still_running.append(job)
                continue
            burned = job.task.real_cost
            settle(job, mechanism, cfg, ledger, rng, tick, queue)
            accepted = job.task.done_at is not None
            flashes.append([job.agent.id, int(accepted)])
            done += accepted
            abandoned += job.task.abandoned
            welfare += job.task.value * job.task.quality * accepted - (job.task.real_cost - burned)
        jobs = still_running

        queue.extend(stream[tick])
        all_tasks.extend(stream[tick])

        waiting = []
        for task in queue:
            if tick - task.arrival > cfg.max_wait:
                task.expired = True
                expired += 1
                continue
            idle = [a for a in agents if a.alive and a.busy_until <= tick]
            choice = select(mechanism, task, idle, ledger, cfg)
            if choice is None:
                waiting.append(task)
                continue
            agent, price = choice
            agent.busy_from = tick
            agent.busy_until = tick + max(1, round(task.work / agent.speed))
            agent.wins += 1
            jobs.append(Job(task, agent, price, agent.busy_until))
        queue = waiting
        if trace is not None:
            trace.append(
                {
                    # per agent: state (0 idle, 1 working, 2 bust), progress, capital, jobs taken
                    'a': [
                        [
                            2 if not a.alive else int(a.busy_until > tick),
                            round((tick - a.busy_from) / max(1, a.busy_until - a.busy_from), 2) if a.busy_until > tick else 0,
                            round(a.capital, 1),
                            a.wins,
                        ]
                        for a in agents
                    ],
                    'q': [round(t.difficulty, 2) for t in queue],
                    'f': flashes,
                    'c': [done, expired, abandoned, round(welfare, 1)],
                }
            )

    return summarize(all_tasks, agents, cfg)


def settle(job: Job, mechanism: str, cfg: Config, ledger: Ledger, rng: random.Random, tick: int, queue: list[Task]) -> None:
    task, agent = job.task, job.agent
    cost = agent.unit_cost * task.work * rng.lognormvariate(-0.02, 0.2)
    quality = sigmoid(cfg.quality_sharpness * (agent.skill[task.type] - task.difficulty) + rng.gauss(0, 1))
    score = quality + rng.gauss(0, cfg.eval_noise)
    accepted = score >= cfg.accept_threshold
    ledger.record(agent.id, task.cell, score, accepted, cost, task.work)

    if mechanism == 'central':
        payment = cost * (1.0 + cfg.central_fee)  # cost-plus, pass or fail
    else:
        payment = job.price if accepted else 0.0  # pay for results only
    agent.capital += payment - cost
    agent.revenue += payment
    agent.profit += payment - cost
    if agent.capital < 0:
        agent.alive = False
    task.spent += payment
    task.real_cost += cost
    task.attempts += 1

    if accepted:
        task.done_at = tick
        task.quality = quality
    elif task.attempts >= cfg.max_attempts:
        task.abandoned = True
    else:
        queue.insert(0, task)


def gini(values: list[float]) -> float:
    xs = sorted(max(0.0, v) for v in values)
    total = sum(xs)
    if total == 0:
        return 0.0
    n = len(xs)
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(xs)) / (n * total)


def percentile(xs: list[float], q: float) -> float:
    if not xs:
        return float('nan')
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def summarize(all_tasks: list[Task], agents: list[Agent], cfg: Config) -> dict:
    measured = [t for t in all_tasks if cfg.warmup <= t.arrival < cfg.ticks - cfg.tail]
    done = [t for t in measured if t.done_at is not None]
    n, nd = len(measured), max(1, len(done))
    times = [float(t.done_at - t.arrival) for t in done if t.done_at is not None]
    spend = sum(t.spent for t in measured)
    burn = sum(t.real_cost for t in measured)
    delivered = sum(t.value * t.quality for t in done)
    revenue = [a.revenue for a in agents]
    total_wins = max(1, sum(a.wins for a in agents))
    bands = {}
    for i, name in enumerate(('easy', 'mid', 'hard')):
        band = [t for t in measured if t.cell % BUCKETS == i]
        bands[f'completion_{name}'] = sum(t.done_at is not None for t in band) / max(1, len(band))
        bands[f'welfare_{name}'] = sum(t.value * t.quality - t.real_cost for t in band) / max(1, len(band))
    return {
        **bands,
        'tasks': n,
        'completion_rate': len(done) / n,
        'abandon_rate': sum(t.abandoned for t in measured) / n,
        'expire_rate': sum(t.expired for t in measured) / n,
        'quality': sum(t.quality for t in done) / nd,
        'attempts': sum(t.attempts for t in measured) / n,
        'time_mean': sum(times) / nd,
        'time_p90': percentile(times, 0.9),
        'spend_per_done': spend / nd,
        'burn_per_done': burn / nd,
        'spend_pct_budget': spend / sum(t.budget for t in measured),
        # Welfare ignores transfers: value delivered minus resources burned.
        'welfare_per_task': (delivered - burn) / n,
        # What the coordinator keeps: value delivered minus what it paid out.
        'surplus_per_task': (delivered - spend) / n,
        'revenue_gini': gini(revenue),
        'top1_revenue_share': max(revenue) / max(1e-9, sum(revenue)),
        'wins_hhi': sum((a.wins / total_wins) ** 2 for a in agents),
        'survivors': sum(a.alive for a in agents),
        'agent_profit': sum(a.profit for a in agents) / len(agents),
    }
