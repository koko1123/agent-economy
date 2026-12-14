"""Render the real-agent replay GIFs and charts in docs/. Run after agent_economy.real.replay."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from agent_economy.real.replay import MECHANISMS, Cfg, baselines, calibration, load, simulate

from .render import COLOR, GRID, MUTED, SURFACE, TEXT, Canvas, frame, results_chart, save_gif

SEED, FRAMES = 0, 120
SHORT = {
    'llama-3.2-3b': 'Llama 3.2 3B',
    'mistral-small-3-2-24b-instruct': 'Mistral Small',
    'google-gemma-3-27b-it': 'Gemma 3 27B',
    'openai-gpt-4o-mini-2024-07-18': 'GPT-4o mini',
    'llama-3.3-70b': 'Llama 3.3 70B',
    'deepseek-v4-flash': 'DeepSeek V4 Fl.',
    'openai-gpt-oss-120b': 'GPT-OSS 120B',
    'claude-haiku-5-5': 'Haiku 5.5',
    'openai-gpt-6-luna': 'GPT-6 Luna',
    'gemini-3-8-flash': 'Gemini 3.8 Fl.',
    'claude-sonnet-5-5': 'Sonnet 5.5',
    'claude-opus-5-5': 'Opus 5.5',
}
NARROW = {
    'GPT-OSS 120B': 'GPT-OSS',
    'DeepSeek V4 Fl.': 'DeepSeek',
    'Gemini 3.8 Fl.': 'Gemini 3.8',
    'Mistral Small': 'Mistral Sm.',
    'Gemma 3 27B': 'Gemma 3',
    'Llama 3.3 70B': 'Llama 3.3',
    'Llama 3.2 3B': 'Llama 3.2',
}
CHARTS = [
    ('welfare_per_task', 'Welfare per task (USD x1000)', '{:.1f}', 1000),
    ('completion_rate', 'Tasks completed', '{:.0f}%', 100),
    ('attempts', 'Attempts per task', '{:.2f}', 1),
    ('burn_per_done', 'Real cost per completed task (USD x1000)', '{:.2f}', 1000),
    ('time_mean', 'Mean completion time (seconds)', '{:.0f}', 1),
    ('top1_revenue_share', 'Top agent share of revenue', '{:.0f}%', 100),
]


def build_trace(m, cfg: Cfg) -> dict:
    cfg = replace(cfg, stream=600)  # a cold start, short enough to watch
    base = baselines(m, cfg)
    runs = {}
    for mech in MECHANISMS:
        ticks: list = []
        simulate(mech, m, cfg, SEED, trace=ticks)
        runs[mech] = ticks
    length = max(len(r) for r in runs.values())
    for run in runs.values():  # hold the final state of a mechanism that finished early
        last = {**run[-1], 'f': []}
        run.extend(last for _ in range(length - len(run)))
    step = max(1, length // FRAMES)
    return {
        'real': True,
        'seed': SEED,
        'start': 0,
        'ticks': length,
        'step': step,
        'title': f'{len(m.agents)} real LLM agents, one task stream, three ways to hand out work',
        'note': f'Real model calls on Venice, replayed from a cold start. {cfg.stream} tasks. Agents sorted by measured accuracy, best first.',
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


def calibration_chart(m, out: Path) -> None:
    cal = calibration(m)
    c = Canvas(1200, 675)
    c.text(28, 34, 'Do the agents know when they are right?', 22, bold=True, anchor='lm')
    c.text(28, 62, 'Each dot is one model: the confidence it stated when bidding against how often its answer was actually correct.', 13, MUTED)
    x0, x1, y0, y1 = 110, 1010, 590, 130
    for k in range(6):
        f = k / 5
        x, y = x0 + (x1 - x0) * f, y0 + (y1 - y0) * f
        c.line([(x0, y), (x1, y)], GRID, 1)
        c.text(x0 - 12, y, f'{f:.0%}', 12, MUTED, anchor='rm', mono=True)
        c.text(x, y0 + 14, f'{f:.0%}', 12, MUTED, anchor='ma', mono=True)
    c.line([(x0, y0), (x1, y1)], MUTED, 1)
    c.text(x0 + (x1 - x0) * 0.33, y0 + (y1 - y0) * 0.33 - 16, 'perfectly calibrated', 12, MUTED, anchor='rm')
    c.text((x0 + x1) / 2, y0 + 44, 'mean stated confidence', 13, TEXT, anchor='ma')
    c.text(28, 96, 'share of answers correct', 13, TEXT)
    points = sorted(((v['mean_confidence'], v['accuracy'], SHORT.get(n, n)) for n, v in cal.items() if v.get('bids')), key=lambda p: p[1])
    last_y = {'l': 1e9, 'r': 1e9}
    for conf, acc, name in points:
        x, y = x0 + (x1 - x0) * conf, y0 + (y1 - y0) * acc
        c.dot(x, y, 6, COLOR['central'], ring=SURFACE)
        side = 'r' if conf >= 0.9 else 'l'
        ly = min(y, last_y[side] - 16)  # nudge labels apart when dots sit close together
        last_y[side] = ly
        c.text(x - 14 if side == 'l' else x + 14, ly, f'{name}  {acc:.0%}', 12, TEXT, anchor='rm' if side == 'l' else 'lm')
    c.text(28, 652, 'Real model calls on Venice. Confidence was asked for before the model attempted the task.', 11, MUTED, anchor='lm')
    c.final().save(out)
    print(out)


def main() -> None:
    docs = Path('docs')
    m, cfg = load(), Cfg()
    results = json.loads(Path('real/results.json').read_text())
    seeds = len(results['variants']['baseline']['central'])
    results_chart(
        results['variants']['baseline'],
        docs / 'real-results.png',
        charts=CHARTS,
        title=f'Real LLM agents: market vs. central planner, {seeds} replays',
        note='Every bid and answer is a real model call; allocation is replayed over the recorded calls. Bars start at zero.',
        whiskers='whiskers: 95% CI across replays',
    )
    calibration_chart(m, docs / 'real-calibration.png')
    trace = build_trace(m, cfg)
    scale = {
        'capital': max(a[2] for run in trace['runs'].values() for snap in run for a in snap['a']),
        'welfare': max(max(s['c'][3] for s in run) for run in trace['runs'].values()) * 1.05,
    }
    indices = list(range(0, trace['ticks'], trace['step'])) + [trace['ticks'] - 1]
    race = [frame(trace, i, MECHANISMS, scale) for i in indices]
    save_gif(race, docs / 'real-race.gif')
    race[-1].save(docs / 'real-race-final.png')
    for mech in MECHANISMS:
        save_gif([frame(trace, i, (mech,), scale) for i in indices], docs / f'real-{mech}.gif')


if __name__ == '__main__':
    main()
