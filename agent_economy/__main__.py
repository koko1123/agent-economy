"""CLI: `python3 -m agent_economy run` and `python3 -m agent_economy sweep`."""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import replace

from .sim import MECHANISMS, Config, simulate

METRICS = [
    ('completion_rate', 'completed', '{:.1%}'),
    ('abandon_rate', 'abandoned after 3 failed attempts', '{:.1%}'),
    ('expire_rate', 'expired with no taker', '{:.1%}'),
    ('completion_easy', 'completed, easy third', '{:.1%}'),
    ('completion_mid', 'completed, middle third', '{:.1%}'),
    ('completion_hard', 'completed, hard third', '{:.1%}'),
    ('quality', 'quality of accepted work (0-1)', '{:.3f}'),
    ('attempts', 'attempts per task', '{:.2f}'),
    ('time_mean', 'completion time, mean (ticks)', '{:.1f}'),
    ('time_p90', 'completion time, p90 (ticks)', '{:.1f}'),
    ('spend_per_done', 'coordinator spend per completed task', '{:.2f}'),
    ('burn_per_done', 'real resource cost per completed task', '{:.2f}'),
    ('surplus_per_task', 'coordinator surplus per task', '{:.2f}'),
    ('welfare_per_task', 'welfare per task (value - resources)', '{:.2f}'),
    ('welfare_easy', 'welfare per task, easy third', '{:.2f}'),
    ('welfare_mid', 'welfare per task, middle third', '{:.2f}'),
    ('welfare_hard', 'welfare per task, hard third', '{:.2f}'),
    ('revenue_gini', 'revenue Gini across agents', '{:.3f}'),
    ('top1_revenue_share', 'top agent share of revenue', '{:.1%}'),
    ('survivors', 'agents still solvent at the end', '{:.1f}'),
]


def run_all(cfg: Config, seeds: int) -> dict[str, list[dict]]:
    return {m: [simulate(m, cfg, s) for s in range(seeds)] for m in MECHANISMS}


def mean_ci(xs: list[float]) -> tuple[float, float]:
    mean = statistics.fmean(xs)
    half = 1.96 * statistics.stdev(xs) / len(xs) ** 0.5 if len(xs) > 1 else 0.0
    return mean, half


def table(results: dict[str, list[dict]]) -> str:
    lines = ['| metric | ' + ' | '.join(MECHANISMS) + ' |', '|---|' + '---|' * len(MECHANISMS)]
    for key, label, fmt in METRICS:
        cells = []
        for m in MECHANISMS:
            mean, half = mean_ci([r[key] for r in results[m]])
            cells.append(f'{fmt.format(mean)} ± {fmt.format(half).rstrip("%")}')
        lines.append(f'| {label} | ' + ' | '.join(cells) + ' |')
    return '\n'.join(lines)


def paired_wins(results: dict[str, list[dict]], key: str) -> str:
    """How often each mechanism is the best on `key` across seeds (same inputs per seed)."""
    seeds = len(results[MECHANISMS[0]])
    wins = {m: 0 for m in MECHANISMS}
    for s in range(seeds):
        wins[max(MECHANISMS, key=lambda m: results[m][s][key])] += 1
    return ', '.join(f'{m} {wins[m]}/{seeds}' for m in MECHANISMS)


def paired_diff(results: dict[str, list[dict]], key: str, a: str, b: str) -> str:
    mean, half = mean_ci([x[key] - y[key] for x, y in zip(results[a], results[b])])
    return f'{a} - {b}: {mean:+.2f} ± {half:.2f}'


SWEEPS = {
    'eval_noise': [0.0, 0.15, 0.3, 0.5],
    'overconfidence_sd': [0.0, 0.5, 1.0, 2.0],
    'arrival_rate': [0.5, 1.0, 1.5, 2.0],
    'n_agents': [4, 12, 30],
    'start_capital': [15.0, 50.0, 500.0],
}


def sweep(cfg: Config, seeds: int) -> str:
    out = []
    for param, values in SWEEPS.items():
        out.append(f'\n### {param}\n')
        out.append('| value | ' + ' | '.join(f'{m} welfare' for m in MECHANISMS) + ' | ' + ' | '.join(f'{m} time' for m in MECHANISMS) + ' | best on welfare |')
        out.append('|---|' + '---|' * (2 * len(MECHANISMS) + 1))
        for v in values:
            res = run_all(replace(cfg, **{param: v}), seeds)
            welfare = [f'{mean_ci([r["welfare_per_task"] for r in res[m]])[0]:.2f}' for m in MECHANISMS]
            time = [f'{mean_ci([r["time_mean"] for r in res[m]])[0]:.1f}' for m in MECHANISMS]
            out.append(f'| {v} | ' + ' | '.join(welfare + time) + f' | {paired_wins(res, "welfare_per_task")} |')
    return '\n'.join(out)


def main() -> None:
    parser = argparse.ArgumentParser(prog='agent_economy')
    parser.add_argument('command', choices=['run', 'sweep'])
    parser.add_argument('--seeds', type=int, default=30)
    parser.add_argument('--json', help='write per-seed results to this path (run only)')
    for name, default in Config().__dict__.items():
        parser.add_argument(f'--{name.replace("_", "-")}', type=type(default), default=default)
    args = parser.parse_args()
    cfg = Config(**{k: getattr(args, k) for k in Config().__dict__})

    if args.command == 'sweep':
        print(sweep(cfg, args.seeds))
        return
    results = run_all(cfg, args.seeds)
    print(f'{args.seeds} seeds, mean ± 95% CI. Same agents and tasks replayed under each mechanism.\n')
    print(table(results))
    print(f'\nBest on welfare per seed:  {paired_wins(results, "welfare_per_task")}')
    print(f'Best on coordinator surplus per seed:  {paired_wins(results, "surplus_per_task")}')
    print('Paired welfare differences (95% CI):')
    for a, b in (('lowest_price', 'central'), ('reputation', 'central'), ('reputation', 'lowest_price')):
        print(f'  {paired_diff(results, "welfare_per_task", a, b)}')
    if args.json:
        with open(args.json, 'w') as f:
            json.dump({'config': cfg.__dict__, 'results': results}, f, indent=1)


if __name__ == '__main__':
    main()
