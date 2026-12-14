"""Render the attempt-then-bid result as a video: planner and auction working the same 180 tasks.

Usage: uv run --with pillow --with imageio-ffmpeg python -m viz.render_post
"""

from __future__ import annotations

import random
import subprocess
import tempfile
from pathlib import Path

from agent_economy.real.postattempt import GRID as TUNING
from agent_economy.real.postattempt import Data, Model, cheap_pool, evidence_auction, load, planner

from .render import COLOR, FAIL, GRID, MUTED, PASS, TEXT, TILE, Canvas
from .render_real import SHORT

DROP, PENALTY, FOLDS = 'claude-haiku-5-5', 3.0, 10
EXPENSIVE = {'claude-sonnet-5-5', 'claude-opus-5-5', 'gemini-3-8-flash'}
GOLD = '#d39b1e'
W, H, FPS, HOLD = 1280, 720, 24, 3
SIDES = [('planner', 'Central planner', 'Sends each task to the agent with the best track record.', COLOR['planner']),
         ('auction', 'Attempt-then-bid auction', 'Cheap agents attempt first. A bid wins only if two attempts agree.', COLOR['v5'])]


def replay() -> tuple[Data, list[dict]]:
    """One cross-fitted pass: every task is scored with records fitted on the other nine folds."""
    full = load()
    keep = [i for i, a in enumerate(full.agents) if a != DROP]
    d = Data([full.agents[i] for i in keep], full.tasks, [full.obs[i] for i in keep], full.value, full.cell)
    order = list(range(len(d.tasks)))
    random.Random('cv-0').shuffle(order)
    rows: dict = {}
    for f in range(FOLDS):
        test = order[f::FOLDS]
        held = set(test)
        train = [t for t in order if t not in held]
        m = Model(d, train)
        pool = cheap_pool(d, train)
        best = max(TUNING, key=lambda g: sum(evidence_auction(d, m, t, PENALTY, pool=pool, **g) for t in train))
        for t in test:
            row = {}
            for key, fn, extra in (('planner', planner, {}), ('auction', evidence_auction, best)):
                log: list = []
                welfare = fn(d, m, t, PENALTY, pool=pool, log=log, **extra)
                shipper = next((a for a, _, note in reversed(log) if 'shipped' in note), None)
                row[key] = {
                    'log': [(SHORT.get(d.agents[a], d.agents[a]), usd, note) for a, usd, note in log],
                    'welfare': welfare,
                    'spent': sum(usd for _, usd, _ in log),
                    'wrong': shipper is not None and not d.obs[shipper][t].correct,
                    'expensive': any(d.agents[a] in EXPENSIVE for a, _, _ in log),
                }
            rows[t] = row
    return d, [rows[t] for t in sorted(rows)]


def draw(d: Data, rows: list[dict], upto: int, final: bool) -> Canvas:
    c = Canvas(W, H)
    c.text(40, 40, 'When the reliable models are expensive, an auction beats the planner', 25, bold=True, anchor='lm')
    c.text(40, 72, '11 real LLMs, the same 180 tasks. No free grader: a wrong answer that ships costs 3x the task\'s value.', 14, MUTED, anchor='lm')
    for k, (key, name, rule, colour) in enumerate(SIDES):
        x = 40 + k * 620
        done = rows[: upto + 1]
        c.rect(x, 104, 14, 14, fill=colour, r=3)
        c.text(x + 24, 111, name, 19, bold=True, anchor='lm')
        c.text(x, 138, rule, 13, MUTED, anchor='lm')
        # the task in hand
        c.rect(x, 160, 580, 104, fill=TILE, r=8)
        task = d.tasks[upto]
        c.text(x + 16, 180, f'TASK {upto + 1} OF {len(rows)}   {task.type}, worth ${d.value[upto]:.3f}', 11, MUTED, anchor='lm')
        for j, (agent, usd, note) in enumerate(rows[upto][key]['log'][-3:]):
            y = 204 + j * 20
            c.text(x + 16, y, agent, 13, TEXT, anchor='lm', bold=True)
            c.text(x + 150, y, note, 13, TEXT, anchor='lm')
            c.text(x + 564, y, f'${usd:.4f}', 12, MUTED, anchor='rm', mono=True)
        # one square per task
        for t, row in enumerate(done):
            r = row[key]
            fill = FAIL if r['wrong'] else GOLD if r['expensive'] else PASS
            c.rect(x + (t % 30) * 19.4, 284 + (t // 30) * 19.4, 16, 16, fill=fill, r=3)
        for t in range(len(done), len(rows)):
            c.rect(x + (t % 30) * 19.4, 284 + (t // 30) * 19.4, 16, 16, fill=TILE, r=3)
        wrong = sum(r[key]['wrong'] for r in done)
        costly = sum(r[key]['expensive'] for r in done)
        spent = sum(r[key]['spent'] for r in done)
        welfare = sum(r[key]['welfare'] for r in done)
        for j, (value, label) in enumerate(((str(wrong), 'wrong answers shipped'), (str(costly), 'tasks sent to an expensive model'), (f'${spent:.2f}', 'spent on model calls'))):
            c.text(x + j * 195, 440, value, 30, TEXT, anchor='lm', mono=True)
            c.text(x + j * 195, 468, label, 12, MUTED, anchor='lm')
        c.text(x, 532, f'${welfare:.2f}', 54, colour if final else TEXT, anchor='lm', mono=True, bold=True)
        c.text(x, 574, 'welfare: value delivered, minus penalties, minus spend', 12, MUTED, anchor='lm')
    c.line([(640, 100), (640, 590)], GRID, 1)
    for j, (colour, label) in enumerate(((PASS, 'right, cheap models only'), (GOLD, 'right, used an expensive model'), (FAIL, 'wrong answer shipped'))):
        c.rect(40 + j * 240, 622, 12, 12, fill=colour, r=2)
        c.text(58 + j * 240, 628, label, 12, TEXT, anchor='lm')
    if final:
        a = sum(r['auction']['welfare'] for r in rows)
        p = sum(r['planner']['welfare'] for r in rows)
        c.text(1240, 532, f'+{a / p - 1:.0%}', 54, COLOR['v5'], anchor='rm', mono=True, bold=True)
        c.text(1240, 574, 'welfare, auction over planner, this pass', 12, MUTED, anchor='rm')
    c.text(40, 670, 'One cross-validated pass; records are fitted on other tasks. Averaged over 20 passes: +34%, 95% CI +17% to +51%.', 12, MUTED, anchor='lm')
    c.text(40, 690, 'The roster excludes Haiku 5.5. With it, the planner has a cheap reliable model and the two tie.', 12, MUTED, anchor='lm')
    return c


def main() -> None:
    import imageio_ffmpeg

    d, rows = replay()
    out = Path('docs/attempt-then-bid.mp4')
    with tempfile.TemporaryDirectory() as tmp:
        n = 0
        for i in range(len(rows)):
            img = draw(d, rows, i, final=False).final()
            for _ in range(2):
                img.save(f'{tmp}/{n:05d}.png')
                n += 1
        last = draw(d, rows, len(rows) - 1, final=True).final()
        last.save('docs/attempt-then-bid.png')
        for _ in range(FPS * HOLD):
            last.save(f'{tmp}/{n:05d}.png')
            n += 1
        subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%05d.png',
             '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-movflags', '+faststart', str(out)],
            check=True,
        )
    print(out, f'{out.stat().st_size / 1e6:.1f} MB', f'{n / FPS:.1f} s')


if __name__ == '__main__':
    main()
