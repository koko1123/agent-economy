"""Attempt-then-bid: does an auction fed by post-attempt signals beat a planner that prices from records?

The setting changes in one way from replay.py: there is no free evaluator. Whatever answer the
coordinator accepts is shipped, and a wrong shipped answer costs `penalty` times the task's value.
An attempt that produces no answer at all is still visibly a failure.

Policies are compared per task with no queueing. Track records, signal calibration and thresholds
are fitted on nine tenths of the tasks and scored on the rest (10-fold, repeated 20 times), so the
confidence intervals are over tasks.

Usage: python3 -m agent_economy.real.postattempt
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from .replay import BANDS, band
from .tasks import TYPES, extract, make_tasks, normalize

CUTS = (0.5, 0.8, 0.95, 0.995)  # bins for a self-check confidence


@dataclass
class Obs:
    answer: str | None  # first attempt's answer, None if it produced none
    correct: bool
    usd: float
    answer2: str | None
    usd2: float
    check: float | None  # self-check confidence in the first answer
    check_usd: float
    has2: bool = True  # a second attempt was collected


@dataclass
class Data:
    agents: list[str]
    tasks: list
    obs: list[list[Obs]]  # [agent][task]
    value: list[float]
    cell: list[int]


def load(calls: str = 'real/calls.jsonl', post: str = 'real/post.jsonl', base_budget: float = 0.02) -> Data:
    first, second, check = {}, {}, {}
    for line in Path(calls).read_text().splitlines():
        r = json.loads(line)
        if r['kind'] == 'solve' and not r['error']:
            first[(r['agent'], r['task'])] = r
    for line in Path(post).read_text().splitlines():
        r = json.loads(line)
        if not r['error']:
            (second if r['kind'] == 'solve2' else check)[(r['agent'], r['task'])] = r
    agents = sorted({a for a, _ in first})
    tasks = make_tasks(max(t for _, t in first) + 1)
    obs = []
    for a in agents:
        row = []
        for t in tasks:
            f, s, c = first[(a, t.id)], second.get((a, t.id)), check.get((a, t.id))
            answer = extract(f['content'])
            row.append(
                Obs(
                    answer=answer,
                    correct=answer == normalize(t.answer),
                    usd=f['usd'],
                    answer2=s.get('answer') if s else None,
                    usd2=s['usd'] if s else 0.0,
                    check=c.get('confidence') if c else None,
                    check_usd=c['usd'] if c else 0.0,
                    has2=s is not None,
                )
            )
        obs.append(row)
    value = [base_budget * (0.25 + t.difficulty) * 1.5 for t in tasks]
    cell = [TYPES.index(t.type) * BANDS + band(t.difficulty) for t in tasks]
    return Data(agents, tasks, obs, value, cell)


def auc(pairs: list[tuple[float, bool]]) -> tuple[float | None, int]:
    right = [s for s, ok in pairs if ok]
    wrong = [s for s, ok in pairs if not ok]
    if not right or not wrong:
        return None, 0
    return sum((r > w) + 0.5 * (r == w) for r in right for w in wrong) / (len(right) * len(wrong)), len(right) * len(wrong)


def within_cell_auc(d: Data, a: int, signal) -> float | None:
    """AUC of a signal for correctness, pooled within (type, difficulty band) cells."""
    num = den = 0.0
    for k in range(len(TYPES) * BANDS):
        pairs = [(signal(o), o.correct) for t, o in enumerate(d.obs[a]) if d.cell[t] == k and o.answer is not None and signal(o) is not None]
        value, weight = auc(pairs)
        if value is not None:
            num, den = num + value * weight, den + weight
    return num / den if den else None


def signal_quality(d: Data, bids: dict) -> list[dict]:
    rows = []
    for a, name in enumerate(d.agents):
        answered = [o for o in d.obs[a] if o.answer is not None]
        agree = [o for o in answered if o.has2 and o.answer2 == o.answer]
        differ = [o for o in answered if o.has2 and o.answer2 != o.answer]
        rows.append(
            {
                'agent': name,
                'accuracy': sum(o.correct for o in d.obs[a]) / len(d.obs[a]),
                'no_answer': 1 - len(answered) / len(d.obs[a]),
                'auc_before': bids.get(name),
                'auc_check': within_cell_auc(d, a, lambda o: o.check),
                'auc_agree': within_cell_auc(d, a, lambda o: float(o.answer2 == o.answer) if o.has2 else None),
                'right_if_agree': sum(o.correct for o in agree) / len(agree) if agree else None,
                'right_if_differ': sum(o.correct for o in differ) / len(differ) if differ else None,
                'agree_rate': len(agree) / (len(agree) + len(differ)) if agree or differ else None,
            }
        )
    return rows


class Model:
    """Everything a coordinator (or an agent about itself) can learn from the training tasks."""

    def __init__(self, d: Data, train: list[int]):
        self.d = d
        n_agents, n_cells = len(d.agents), len(TYPES) * BANDS
        self.p_cell = [[0.5] * n_cells for _ in range(n_agents)]
        self.cost = [[0.0] * len(TYPES) for _ in range(n_agents)]
        self.p_check = [defaultdict(lambda: 0.5) for _ in range(n_agents)]
        self.p_agree = [{True: 0.5, False: 0.5} for _ in range(n_agents)]
        for a in range(n_agents):
            for k in range(n_cells):
                rows = [d.obs[a][t] for t in train if d.cell[t] == k]
                self.p_cell[a][k] = (1 + sum(o.correct for o in rows)) / (2 + len(rows))
            for kind in range(len(TYPES)):
                rows = [d.obs[a][t] for t in train if d.cell[t] // BANDS == kind]
                self.cost[a][kind] = statistics.fmean(o.usd for o in rows) if rows else 0.0
            answered = [d.obs[a][t] for t in train if d.obs[a][t].answer is not None]
            base = (1 + sum(o.correct for o in answered)) / (2 + len(answered))
            for b in range(len(CUTS) + 1):
                rows = [o for o in answered if o.check is not None and self.bin(o.check) == b]
                self.p_check[a][b] = (2 * base + sum(o.correct for o in rows)) / (2 + len(rows))
            for flag in (True, False):
                rows = [o for o in answered if o.has2 and (o.answer2 == o.answer) == flag]
                self.p_agree[a][flag] = (2 * base + sum(o.correct for o in rows)) / (2 + len(rows))

        # How often an answer is right when 2, or 3 or more, different cheap agents land on it.
        pool = cheap_pool(d, train)
        hits, seen = {2: 0, 3: 0}, {2: 0, 3: 0}
        for t in train:
            groups: dict = defaultdict(list)
            for a in pool:
                if d.obs[a][t].answer is not None:
                    groups[d.obs[a][t].answer].append(a)
            for members in groups.values():
                if len(members) >= 2:
                    n = min(len(members), 3)
                    seen[n] += 1
                    hits[n] += d.obs[members[0]][t].correct
        self.p_cons = {n: (1 + hits[n]) / (2 + seen[n]) for n in (2, 3)}

    @staticmethod
    def bin(confidence: float) -> int:
        return sum(confidence >= cut for cut in CUTS)

    def prior(self, a: int, t: int) -> float:
        return self.p_cell[a][self.d.cell[t]]

    def expected_cost(self, a: int, t: int) -> float:
        return self.cost[a][self.d.cell[t] // BANDS]

    def posterior(self, a: int, t: int, signal: str) -> float:
        o = self.d.obs[a][t]
        if o.answer is None:
            return 0.0
        if signal == 'check':
            return self.p_check[a][self.bin(o.check)] if o.check is not None else self.prior(a, t)
        return self.p_agree[a][o.answer2 == o.answer] if o.has2 else self.prior(a, t)

    def ranked(self, t: int, penalty: float, pool: list[int] | None = None) -> list[int]:
        """Agents by expected welfare of shipping their answer, judged from track records."""
        v = self.d.value[t]
        agents = pool if pool is not None else range(len(self.d.agents))
        return sorted(agents, key=lambda a: -(self.prior(a, t) * v - (1 - self.prior(a, t)) * penalty * v - self.expected_cost(a, t)))


def signal_cost(o: Obs, signal: str) -> float:
    return o.check_usd if signal == 'check' else o.usd2


def ship(d: Data, a: int, t: int, penalty: float) -> float:
    o = d.obs[a][t]
    return d.value[t] if o.correct else -penalty * d.value[t]


def planner(d: Data, m: Model, t: int, penalty: float, log: list | None = None, **_) -> float:
    """Pick by track record, ship the answer. A visible non-answer goes to the next agent.

    `log`, here and in evidence_auction, collects (agent, usd, what happened) for display."""
    log = [] if log is None else log
    breakeven, spent = penalty / (1 + penalty), 0.0
    for a in m.ranked(t, penalty)[:3]:
        if m.prior(a, t) < breakeven:
            break
        spent += d.obs[a][t].usd
        if d.obs[a][t].answer is not None:
            log.append((a, d.obs[a][t].usd, 'shipped'))
            return ship(d, a, t, penalty) - spent
        log.append((a, d.obs[a][t].usd, 'no answer'))
    return -spent


def planner_with_signal(d: Data, m: Model, t: int, penalty: float, signal: str, threshold: float, **_) -> float:
    """The planner's twin: it asks each agent it tries for the same post-attempt signal, one at a time."""
    breakeven, spent = penalty / (1 + penalty), 0.0
    best = None  # (posterior, agent) of the most credible answer seen
    for a in m.ranked(t, penalty)[:3]:
        if m.prior(a, t) < breakeven:
            break
        o = d.obs[a][t]
        spent += o.usd
        if o.answer is None:
            continue
        spent += signal_cost(o, signal)
        p = m.posterior(a, t, signal)
        if best is None or p > best[0]:
            best = (p, a)
        if p >= threshold:
            break
    if best is None or best[0] < breakeven:
        return -spent
    return ship(d, best[1], t, penalty) - spent


def attempt_then_bid(d: Data, m: Model, t: int, penalty: float, signal: str, threshold: float, k: int, pool: list[int], consensus: bool, **_) -> float:
    """k cheap agents attempt at once and bid with what they learned. No credible bid: escalate by track record."""
    breakeven, spent = penalty / (1 + penalty), 0.0
    speculators = m.ranked(t, penalty, pool)[:k]
    offers = []
    for a in speculators:
        o = d.obs[a][t]
        spent += o.usd
        if o.answer is None:
            continue
        spent += signal_cost(o, signal)
        offers.append((m.posterior(a, t, signal), a))
    if consensus and len(offers) >= 2:
        votes = Counter(d.obs[a][t].answer for _, a in offers)
        answer, count = votes.most_common(1)[0]
        if count >= 2:  # two different models landing on the same answer is the strongest signal on offer
            winner = max((o for o in offers if d.obs[o[1]][t].answer == answer), key=lambda o: o[0])
            return ship(d, winner[1], t, penalty) - spent
    if offers:
        p, a = max(offers)
        if p >= threshold:
            return ship(d, a, t, penalty) - spent
    for a in m.ranked(t, penalty):  # escalate to the best agent that has not tried
        if a in speculators:
            continue
        if m.prior(a, t) < breakeven:
            break
        spent += d.obs[a][t].usd
        if d.obs[a][t].answer is not None:
            return ship(d, a, t, penalty) - spent
    if offers and max(offers)[0] >= breakeven:
        return ship(d, max(offers)[1], t, penalty) - spent
    return -spent


def evidence_auction(d: Data, m: Model, t: int, penalty: float, threshold: float, k: int, pool: list[int], log: list | None = None, **_) -> float:
    """Cheap agents attempt one at a time and each bid carries its evidence: agreement with an
    earlier bidder, or failing that the agent's own second attempt. The first bid that clears
    the threshold wins. No credible bid: escalate by track record, and an escalated answer that
    matches a cheap bidder's is taken as confirmed."""
    log = [] if log is None else log
    breakeven, spent = penalty / (1 + penalty), 0.0
    speculators = m.ranked(t, penalty, pool)[:k]
    answers: dict = defaultdict(list)
    best = (0.0, None)
    for a in speculators:
        o = d.obs[a][t]
        spent += o.usd
        if o.answer is None:
            log.append((a, o.usd, 'no answer'))
            continue
        answers[o.answer].append(a)
        if len(answers[o.answer]) >= 2:
            p, cost, note = m.p_cons[min(len(answers[o.answer]), 3)], o.usd, 'matches an earlier bid'
        elif o.has2:
            spent += o.usd2
            p, cost = m.p_agree[a][o.answer2 == o.answer], o.usd + o.usd2
            note = 'two attempts agree' if o.answer2 == o.answer else 'two attempts differ'
        else:
            p, cost, note = m.prior(a, t), o.usd, 'one attempt'
        if p > best[0]:
            best = (p, a)
        if p >= threshold:
            log.append((a, cost, note + ', shipped'))
            return ship(d, a, t, penalty) - spent
        log.append((a, cost, note))
    for a in m.ranked(t, penalty):
        if a in speculators:
            continue
        if m.prior(a, t) < breakeven:
            break
        o = d.obs[a][t]
        spent += o.usd
        if o.answer is not None:
            log.append((a, o.usd, 'escalated, shipped'))
            return ship(d, a, t, penalty) - spent
        log.append((a, o.usd, 'escalated, no answer'))
    if best[1] is not None and best[0] >= breakeven:
        log.append((best[1], 0.0, 'best bid, shipped'))
        return ship(d, best[1], t, penalty) - spent
    return -spent


def oracle(d: Data, t: int, penalty: float) -> float:
    return max(0.0, max(d.value[t] * o.correct - o.usd for row in d.obs for o in [row[t]]))


def cheap_pool(d: Data, train: list[int], limit: float = 0.001) -> list[int]:
    """Agents whose attempts cost under a tenth of a cent on average: cheap enough to speculate."""
    return [a for a in range(len(d.agents)) if statistics.fmean(d.obs[a][t].usd for t in train) < limit]


POLICIES = {
    'planner, priced from records': (planner, {}),
    'planner + self-check': (planner_with_signal, {'signal': 'check'}),
    'planner + second attempt': (planner_with_signal, {'signal': 'agree'}),
    'auction: attempt, self-check, bid': (attempt_then_bid, {'signal': 'check', 'consensus': False}),
    'auction: attempt twice, bid': (attempt_then_bid, {'signal': 'agree', 'consensus': False}),
    'auction: attempt, self-check, cross-agent consensus': (attempt_then_bid, {'signal': 'check', 'consensus': True}),
    'auction: sequential bids carrying evidence': (evidence_auction, {}),
}
GRID = [{'threshold': th, 'k': k} for th in (0.7, 0.8, 0.9, 0.95, 0.98) for k in (2, 3, 4)]


def evaluate(d: Data, penalty: float, splits: int, seed: int = 0) -> dict:
    rng = random.Random(f'post-{seed}')
    n = len(d.tasks)
    scores = {name: [] for name in POLICIES}
    scores['oracle'] = []
    for _ in range(splits):
        order = list(range(n))
        rng.shuffle(order)
        train, test = order[: n // 2], order[n // 2:]
        m = Model(d, train)
        pool = cheap_pool(d, train)
        for name, (fn, fixed) in POLICIES.items():
            # Tune the free parameters on the training half only.
            best = max(GRID, key=lambda g: sum(fn(d, m, t, penalty, pool=pool, **fixed, **g) for t in train))
            scores[name].append(1000 * statistics.fmean(fn(d, m, t, penalty, pool=pool, **fixed, **best) for t in test))
        scores['oracle'].append(1000 * statistics.fmean(oracle(d, t, penalty) for t in test))
    return scores


def cross_fit(d: Data, penalty: float, repeats: int = 20, folds: int = 10) -> dict:
    """Score every task with records and thresholds fitted on the other folds. Returns per-task
    welfare (x1000) averaged over repeats, so that tasks are the unit a confidence interval is over."""
    n = len(d.tasks)
    total = {name: [0.0] * n for name in POLICIES}
    for r in range(repeats):
        order = list(range(n))
        random.Random(f'cv-{r}').shuffle(order)
        for f in range(folds):
            test = order[f::folds]
            held = set(test)
            train = [t for t in order if t not in held]
            m = Model(d, train)
            pool = cheap_pool(d, train)
            for name, (fn, fixed) in POLICIES.items():
                best = max(GRID, key=lambda g: sum(fn(d, m, t, penalty, pool=pool, **fixed, **g) for t in train))
                for t in test:
                    total[name][t] += 1000 * fn(d, m, t, penalty, pool=pool, **fixed, **best) / repeats
    return total


def paired(xs: list[float], ys: list[float]) -> tuple[float, float]:
    diff = [x - y for x, y in zip(xs, ys)]
    return statistics.fmean(diff), 1.96 * statistics.stdev(diff) / len(diff) ** 0.5


def summarize(scores: dict) -> dict:
    ref = scores['planner, priced from records']
    out = {}
    for name, xs in scores.items():
        diff = sorted(x - r for x, r in zip(xs, ref))
        out[name] = {
            'welfare': statistics.fmean(xs),
            'diff': statistics.fmean(diff),
            'lo': diff[int(0.025 * len(diff))],
            'hi': diff[int(0.975 * len(diff)) - 1],
            'ahead': sum(x > 0 for x in diff),
            'splits': len(diff),
        }
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', default='real/postattempt.json')
    parser.add_argument('--drop', nargs='*', default=[], help='models to leave out of the roster')
    args = parser.parse_args()
    d = load()
    keep = [i for i, a in enumerate(d.agents) if a not in args.drop]
    d = Data([d.agents[i] for i in keep], d.tasks, [d.obs[i] for i in keep], d.value, d.cell)
    from .replay import calibration as bid_calibration, load as load_matrix  # noqa: E402

    matrix = load_matrix()
    before = {}
    for a, name in enumerate(matrix.agents):  # all models; within-cell AUC of the pre-attempt confidence, for comparison
        num = den = 0.0
        for k in range(len(TYPES) * BANDS):
            pairs = [(c.confidence, c.correct) for t, c in enumerate(matrix.cells[a]) if d.cell[t] == k and c.confidence is not None]
            value, weight = auc(pairs)
            if value is not None:
                num, den = num + value * weight, den + weight
        before[name] = num / den if den else None
    _ = bid_calibration

    quality = signal_quality(d, before)
    fmt = lambda x, pct=False: 'n/a' if x is None else (f'{x:.0%}' if pct else f'{x:.2f}')  # noqa: E731
    print('## What a model knows before and after it attempts a task\n')
    print('AUC for predicting its own correctness, within task type and difficulty band (0.5 is a coin flip).\n')
    print('| agent | accuracy | AUC, confidence before | AUC, self-check after | AUC, two attempts agree | right when they agree | right when they differ |')
    print('|---|---|---|---|---|---|---|')
    for row in sorted(quality, key=lambda r: -r['accuracy']):
        print(
            f'| {row["agent"]} | {row["accuracy"]:.0%} | {fmt(row["auc_before"])} | {fmt(row["auc_check"])} | {fmt(row["auc_agree"])} | '
            f'{fmt(row["right_if_agree"], True)} | {fmt(row["right_if_differ"], True)} |'
        )

    dump = {'quality': quality, 'penalties': {}}
    twin = 'planner + second attempt'
    for penalty in (0.0, 1.0, 3.0):
        per_task = cross_fit(d, penalty)
        ref = per_task['planner, priced from records']
        print(f'\n## A wrong shipped answer costs {penalty:g}x the task value\n')
        print('| policy | welfare x1000 | vs planner from records | vs planner + second attempt |')
        print('|---|---|---|---|')
        dump['penalties'][str(penalty)] = {}
        for name, xs in per_task.items():
            a_mean, a_half = paired(xs, ref)
            b_mean, b_half = paired(xs, per_task[twin])
            dump['penalties'][str(penalty)][name] = {'welfare': statistics.fmean(xs), 'vs_records': [a_mean, a_half], 'vs_twin': [b_mean, b_half]}
            print(f'| {name} | {statistics.fmean(xs):.2f} | {a_mean:+.2f} ± {a_half:.2f} | {b_mean:+.2f} ± {b_half:.2f} |', flush=True)
    Path(args.json).write_text(json.dumps(dump, indent=1))


if __name__ == '__main__':
    main()
