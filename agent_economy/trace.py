"""Record a tick-by-tick replay of one seed under every mechanism, for the visuals."""

from __future__ import annotations

import random

from .sim import MECHANISMS, Config, make_agents, simulate


def record(cfg: Config, seed: int, start: int = 0, length: int | None = None) -> dict:
    """Replay `seed` and keep ticks [start, start + length). Counters restart at `start`."""
    agents = make_agents(cfg, random.Random(f'agents-{seed}'))
    end = cfg.ticks if length is None else start + length
    runs = {}
    for mechanism in MECHANISMS:
        ticks: list = []
        simulate(mechanism, cfg, seed, trace=ticks)
        base = ticks[start - 1]['c'] if start else [0, 0, 0, 0.0]
        base_wins = [a[3] for a in ticks[start - 1]['a']] if start else [0] * len(agents)
        window = ticks[start:end]
        for snap in window:
            snap['c'] = [round(v - b, 1) for v, b in zip(snap['c'], base)]
            for a, w in zip(snap['a'], base_wins):
                a[3] -= w
        runs[mechanism] = window
    return {
        'seed': seed,
        'start': start,
        'ticks': end - start,
        'agents': [
            {'id': a.id, 'skill': round(sum(a.skill) / len(a.skill), 2), 'cost': round(a.unit_cost, 2), 'bias': round(a.bias, 2)}
            for a in agents
        ],
        'runs': runs,
    }
