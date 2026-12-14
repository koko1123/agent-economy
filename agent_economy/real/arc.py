"""The arc: each auction redesign against the planner, on replays not used while designing.

Usage: python3 -m agent_economy.real.arc --seeds 60
"""

from __future__ import annotations

import argparse
import json
import statistics
from dataclasses import replace
from pathlib import Path

from .replay import Cfg, load, simulate

FIRST_SEED = 1000  # the designs were chosen on seeds below 100

# (key, label, mechanism, config changes)
STEPS = [
    ('planner', 'Central planner', 'central', {}),
    ('v1', 'v1  Lowest bid wins, LLM states its confidence', 'lowest_price', {}),
    ('v2', 'v2  Score bids by expected surplus', 'surplus', {'relative_confidence': False}),
    ('v3', 'v3  Coordinator pays the bid fees', 'surplus', {'recalibrate': True, 'coordinator_pays_bids': True}),
    ('v4', 'v4  Invite only the top-ranked agent to bid', 'surplus', {'recalibrate': True, 'coordinator_pays_bids': True, 'shortlist': 1}),
    ('v5', 'v5  No bid call: agents quote from their own record', 'surplus', {'standing_bids': True}),
    ('planner_reserve', 'Planner given the same reserve price', 'central', {'planner_hurdle': 1.5}),
]
LOADS = {'1x': 0.25, '2x': 0.5, '3x': 0.75}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--seeds', type=int, default=60)
    parser.add_argument('--json', default='real/arc.json')
    args = parser.parse_args()
    m = load()
    out: dict = {'seeds': args.seeds, 'steps': [[k, label] for k, label, _, _ in STEPS], 'loads': {}}
    for load_name, load_value in LOADS.items():
        base = Cfg(load=load_value)
        runs = {}
        for key, _, mech, changes in STEPS:
            runs[key] = [simulate(mech, m, replace(base, **changes), FIRST_SEED + s) for s in range(args.seeds)]
        print(f'\n## arrival rate {load_name}\n')
        print('| design | welfare x1000 | vs planner | ahead in | completed | attempts | time (s) | bid share of cost |')
        print('|---|---|---|---|---|---|---|---|')
        summary = {}
        for key, label, _, _ in STEPS:
            r, ref = runs[key], runs['planner']
            diff = [(x['welfare_per_task'] - y['welfare_per_task']) * 1000 for x, y in zip(r, ref)]
            half = 1.96 * statistics.stdev(diff) / len(diff) ** 0.5
            mean = lambda k: statistics.fmean(x[k] for x in r)  # noqa: E731
            summary[key] = {
                'welfare': mean('welfare_per_task') * 1000,
                'diff': statistics.fmean(diff),
                'half': half,
                'ahead': sum(d > 0 for d in diff),
                'completed': mean('completion_rate'),
                'attempts': mean('attempts'),
                'time': mean('time_mean'),
                'bid_share': mean('bid_share_of_burn'),
                'survivors': mean('survivors'),
            }
            v = summary[key]
            print(
                f'| {label} | {v["welfare"]:.2f} | {v["diff"]:+.2f} ± {half:.2f} | {v["ahead"]}/{args.seeds} | '
                f'{v["completed"]:.1%} | {v["attempts"]:.2f} | {v["time"]:.0f} | {v["bid_share"]:.0%} |',
                flush=True,
            )
        out['loads'][load_name] = summary
    Path(args.json).write_text(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
