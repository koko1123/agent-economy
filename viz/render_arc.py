"""Render the auction-redesign arc: a ladder chart and replay GIFs. Run after agent_economy.real.arc."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from agent_economy.real.replay import Cfg, baselines, load, simulate

from .render import COLOR, GRID, MUTED, TEXT, Canvas, frame, save_gif
from .render_real import FRAMES, NARROW, SHORT

SEED, LOAD, WINDOW = 1000, 0.5, 1500
PANELS = [('planner', 'central', {}), ('v1', 'lowest_price', {}), ('v5', 'surplus', {'standing_bids': True})]
BEHIND, AHEAD = COLOR['v1'], COLOR['v5']


def ladder(arc: dict, out: Path) -> None:
    rows = [(label, arc['loads']['1x'][key]) for key, label in arc['steps'] if key.startswith('v')]
    rows += [('v5 at 2x the arrival rate', arc['loads']['2x']['v5']), ('v5 at 3x the arrival rate', arc['loads']['3x']['v5'])]
    c = Canvas(1200, 675)
    c.text(28, 34, 'Five auction designs against the planner', 22, bold=True, anchor='lm')
    c.text(28, 62, f'Welfare per task relative to the central planner, USD x1000. 12 real LLMs, {arc["seeds"]} replays per row.', 13, MUTED)
    lo = min(v['diff'] - v['half'] for _, v in rows)
    hi = max(v['diff'] + v['half'] for _, v in rows)
    x0, x1 = 500, 985
    lo, hi = min(lo, 0.0), max(hi, 0.0)
    scale = (x1 - x0) / (hi - lo)
    zero = x0 - lo * scale
    top, row_h = 112, 62
    for k, (label, v) in enumerate(rows):
        y = top + k * row_h + (26 if k >= 5 else 0)
        c.text(28, y + 18, label, 14, TEXT, anchor='lm')
        width = abs(v['diff']) * scale
        colour = AHEAD if v['diff'] > 0 else BEHIND
        if v['diff'] > 0:
            c.rect(zero - 4, y + 4, width + 4, 28, fill=colour, r=4)
            c.rect(zero - 5, y + 4, 5, 28, fill='#15171c')
        else:
            c.rect(zero - width, y + 4, width + 4, 28, fill=colour, r=4)
            c.rect(zero, y + 4, 5, 28, fill='#15171c')
        end = zero + v['diff'] * scale
        c.line([(end - v['half'] * scale, y + 18), (end + v['half'] * scale, y + 18)], TEXT, 1)
        text = f'{v["diff"]:+.2f}   ahead in {v["ahead"]}/{arc["seeds"]}'
        if v['diff'] > 0:
            c.text(end + v['half'] * scale + 10, y + 18, text, 13, TEXT, anchor='lm', mono=True)
        else:
            c.text(end - v['half'] * scale - 10, y + 18, text, 13, TEXT, anchor='rm', mono=True)
    bottom = top + len(rows) * row_h + 26
    c.line([(zero, top - 8), (zero, bottom)], MUTED, 1)
    c.text(zero, top - 14, 'planner', 12, MUTED, anchor='mb')
    c.line([(28, top + 5 * row_h + 8), (1172, top + 5 * row_h + 8)], GRID, 1)
    c.rect(28, 640, 12, 12, fill=BEHIND, r=2)
    c.text(46, 646, 'behind the planner', 12, TEXT, anchor='lm')
    c.rect(190, 640, 12, 12, fill=AHEAD, r=2)
    c.text(208, 646, 'ahead of the planner', 12, TEXT, anchor='lm')
    c.text(1172, 646, 'whiskers: 95% CI. Replays not used while designing.', 11, MUTED, anchor='rm')
    c.final().save(out)
    print(out)


def build_trace(m, cfg: Cfg, seed: int = SEED) -> dict:
    base = baselines(m, cfg)
    runs = {}
    for key, mech, changes in PANELS:
        ticks: list = []
        simulate(mech, m, replace(cfg, **changes), seed, trace=ticks)
        runs[key] = ticks
    # Show a steady-state window: skip the first fifth of the run, then rebase the counters.
    shortest = min(len(r) for r in runs.values())
    start = int(shortest * 0.25)
    length = min(WINDOW, shortest - start)
    for key, run in runs.items():
        base_c = run[start - 1]['c']
        base_jobs = [a[3] for a in run[start - 1]['a']]
        window = run[start : start + length]
        for snap in window:
            snap['c'] = [round(v - b, 5) for v, b in zip(snap['c'], base_c)]
            for a, jobs in zip(snap['a'], base_jobs):
                a[3] -= jobs
        runs[key] = window
    return {
        'real': True,
        'seed': SEED,
        'start': 0,
        'ticks': length,
        'step': max(1, length // FRAMES),
        'title': 'Same 12 LLMs, same tasks: planner, first auction, final auction',
        'note': f'Real model calls on Venice, replayed at 2x the arrival rate. A {length // 60}-minute window from the middle of a {cfg.stream}-task run.',
        'agents': [
            {
                'id': a,
                'skill': base[name]['accuracy'],
                'label': SHORT.get(name, name[:14]),
                'narrow': NARROW.get(SHORT.get(name, ''), SHORT.get(name, name[:10])),
                'tag': f'{base[name]["accuracy"]:.0%} right',
            }
            for a, name in enumerate(m.agents)
        ],
        'runs': runs,
    }


def main() -> None:
    docs = Path('docs')
    ladder(json.loads(Path('real/arc.json').read_text()), docs / 'arc-ladder.png')
    m = load()
    trace = build_trace(m, Cfg(load=LOAD))
    scale = {
        'capital': max(a[2] for run in trace['runs'].values() for snap in run for a in snap['a']),
        'welfare': max(max(s['c'][3] for s in run) for run in trace['runs'].values()) * 1.05,
    }
    keys = tuple(k for k, _, _ in PANELS)
    indices = list(range(0, trace['ticks'], trace['step'])) + [trace['ticks'] - 1]
    race = [frame(trace, i, keys, scale) for i in indices]
    save_gif(race, docs / 'arc-race.gif')
    race[-1].save(docs / 'arc-race-final.png')
    save_gif([frame(trace, i, ('v5',), scale) for i in indices], docs / 'arc-v5.gif')


if __name__ == '__main__':
    main()
