"""Render the replay GIFs and stills in docs/. Needs Pillow: `make visuals`."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from agent_economy.sim import MECHANISMS, Config
from agent_economy.trace import record

SEED, START, LENGTH, STEP = 4, 1500, 600, 5
S = 2  # supersample factor
SURFACE, TILE, TILE_DIM, GRID = '#15171c', '#1f2229', '#191b20', '#2c3038'
TEXT, MUTED = '#eef0f3', '#9aa0ab'
PASS, FAIL = '#0aac23', '#eb6263'
COLOR = {'central': '#338ced', 'lowest_price': '#e76624', 'reputation': '#00a888', 'planner': '#338ced', 'v1': '#e76624', 'v5': '#00a888'}
NAME = {
    'central': 'Central planner',
    'lowest_price': 'Lowest-price auction',
    'reputation': 'Reputation-weighted auction',
    'planner': 'Central planner',
    'v1': 'Auction v1: models bid',
    'v5': 'Auction v5: track-record quotes',
}
RULE = {
    'central': 'Planner assigns from its own records. Pays cost + 10%.',
    'lowest_price': 'Lowest bid wins. Paid only if the work passes.',
    'reputation': 'Best reputation² ÷ bid wins. Paid only on a pass.',
    'planner': 'Planner assigns from its own records. Pays cost + 10%.',
    'v1': 'Each model states its confidence. Lowest bid wins.',
    'v5': 'No bid call. Quote = own cost ÷ own pass rate.',
}
PANEL_W, GUTTER, HEIGHT = 400, 20, 720


def font(size: int, mono: bool = False, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = '/System/Library/Fonts/SFNSMono.ttf' if mono else '/System/Library/Fonts/SFNS.ttf'
    try:
        f = ImageFont.truetype(path, size * S)
        if bold:
            try:
                axes = f.get_variation_axes()
                f.set_variation_by_axes([700 if 'eight' in str(a['name']) else a['default'] for a in axes])
            except (OSError, ValueError):
                pass
        return f
    except OSError:
        return ImageFont.load_default(size * S)


F = {}


def fnt(size: int, mono: bool = False, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, mono, bold)
    if key not in F:
        F[key] = font(size, mono, bold)
    return F[key]


class Canvas:
    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.img = Image.new('RGB', (w * S, h * S), SURFACE)
        self.d = ImageDraw.Draw(self.img)

    def rect(self, x, y, w, h, fill=None, outline=None, r=0, width=1):
        self.d.rounded_rectangle([x * S, y * S, (x + w) * S, (y + h) * S], radius=r * S, fill=fill, outline=outline, width=width * S)

    def text(self, x, y, s, size=12, fill=TEXT, anchor='la', mono=False, bold=False):
        self.d.text((x * S, y * S), s, font=fnt(size, mono, bold), fill=fill, anchor=anchor)

    def line(self, pts, fill, width=2):
        self.d.line([(x * S, y * S) for x, y in pts], fill=fill, width=width * S, joint='curve')

    def dot(self, x, y, r, fill, ring=None):
        if ring:
            self.d.ellipse([(x - r - 2) * S, (y - r - 2) * S, (x + r + 2) * S, (y + r + 2) * S], fill=ring)
        self.d.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=fill)

    def final(self) -> Image.Image:
        return self.img.resize((self.w, self.h), Image.LANCZOS)


def agent_label(meta: dict) -> str:
    return meta.get('label') or f'A{meta["id"]:02d}'


def tag(meta: dict) -> str:
    return meta.get('tag') or 'skill ' + f'{meta["skill"]:.2f}'.replace('0.', '.')


def clock(trace: dict, i: int) -> str:
    return f't = {i}s' if trace.get('real') else f'tick {trace["start"] + i}'


def cash(trace: dict, value: float, word: str = '') -> str:
    return f'${value:,.2f}' if trace.get('real') else f'{word}{value:,.0f}'


def grey(difficulty: float) -> str:
    v = int(70 + 170 * min(1.0, max(0.0, (difficulty - 0.1) / 0.8)))
    return f'#{v:02x}{v:02x}{min(255, v + 6):02x}'


def panel(c: Canvas, x0: int, mech: str, trace: dict, i: int, scale: dict) -> None:
    run = trace['runs'][mech]
    snap = run[i]
    color = COLOR[mech]
    c.rect(x0, 62, 12, 12, fill=color, r=2)
    c.text(x0 + 20, 68, NAME[mech], 17, anchor='lm', bold=True)
    c.text(x0, 86, RULE[mech], 12, MUTED)

    # Open tasks, brighter = harder.
    c.text(x0, 118, 'OPEN TASKS', 10, MUTED)
    c.text(x0 + PANEL_W, 118, str(len(snap['q'])), 12, TEXT, anchor='ra', mono=True)
    for k, diff in enumerate(snap['q'][:72]):
        c.rect(x0 + (k % 36) * 11 + 2, 138 + (k // 36) * 11, 9, 9, fill=grey(diff), r=2)

    # Agents, best skill first.
    order = sorted(trace['agents'], key=lambda a: -a['skill'])
    flashes = {}
    for back in range(trace.get('step', STEP) + 2):
        if i - back >= 0:
            for agent, ok in run[i - back]['f']:
                flashes.setdefault(agent, ok)
    tw, th, gap = (PANEL_W - 24) / 4, 84, 8
    for k, meta in enumerate(order):
        state, progress, capital, jobs = snap['a'][meta['id']]
        tx, ty = x0 + (k % 4) * (tw + gap), 172 + (k // 4) * (th + gap)
        bust = state == 2
        flash = flashes.get(meta['id']) if not bust else None
        outline = None if flash is None else (PASS if flash else FAIL)
        c.rect(tx, ty, tw, th, fill=TILE_DIM if bust else TILE, outline=outline, r=6, width=2)
        ink = MUTED if bust else TEXT
        c.text(tx + 8, ty + 8, meta.get('narrow') or agent_label(meta), 10 if trace.get('real') else 11, ink, mono=not trace.get('real'), bold=bool(trace.get('real')))
        c.text(tx + tw - 8, ty + 8, tag(meta).split(' right')[0], 10, MUTED, anchor='ra')
        if bust:
            c.text(tx + tw / 2, ty + 46, 'bust', 13, MUTED, anchor='mm')
            continue
        c.rect(tx + 8, ty + 32, tw - 16, 6, fill=GRID, r=3)
        c.rect(tx + 8, ty + 32, max(6, (tw - 16) * min(1.0, capital / scale['capital'])), 6, fill=color, r=3)
        c.text(tx + 8, ty + 43, cash(trace, capital, 'capital '), 10, MUTED)
        if state == 1:
            c.rect(tx + 8, ty + 57, tw - 16, 4, fill=GRID, r=2)
            c.rect(tx + 8, ty + 57, max(4, (tw - 16) * progress), 4, fill=TEXT, r=2)
        if flash is not None:
            c.text(tx + tw - 8, ty + 70, '+ pass' if flash else 'x fail', 10, PASS if flash else FAIL, anchor='rm', bold=True)
        else:
            c.text(tx + tw - 8, ty + 70, f'{jobs} jobs', 10, MUTED, anchor='rm')
            if state == 0:
                c.text(tx + 8, ty + 70, 'idle', 10, MUTED, anchor='lm')

    done, expired, abandoned, welfare = snap['c']
    for k, (label, value) in enumerate((('completed', done), ('expired, no taker', expired), ('abandoned', abandoned))):
        cx = x0 + k * (PANEL_W / 3)
        c.text(cx, 462, f'{value:.0f}', 20, TEXT, mono=True)
        c.text(cx, 488, label, 10, MUTED)

    # Cumulative welfare so far, shared y-scale across panels.
    top, bottom, right = 530, 680, x0 + PANEL_W - 52
    c.text(x0, 512, 'WELFARE SO FAR (value delivered − resources burned)', 10, MUTED)
    for frac in (0.0, 0.5, 1.0):
        y = bottom - frac * (bottom - top)
        c.line([(x0, y), (right, y)], GRID, 1)
    pts = [(x0 + (right - x0) * j / (len(run) - 1), bottom - (bottom - top) * max(0.0, run[j]['c'][3]) / scale['welfare']) for j in range(0, i + 1, 2)]
    if len(pts) > 1:
        c.line(pts, color, 2)
    px, py = pts[-1]
    c.dot(px, py, 4, color, ring=SURFACE)
    c.text(px + 10, py, cash(trace, welfare), 13, TEXT, anchor='lm', mono=True)


def recent_flashes(run: list, i: int, trace: dict) -> dict:
    flashes: dict = {}
    for back in range(trace.get('step', STEP) + 2):
        if i - back >= 0:
            for agent, ok in run[i - back]['f']:
                flashes.setdefault(agent, ok)
    return flashes


def wide_frame(trace: dict, i: int, mech: str, scale: dict) -> Image.Image:
    """One mechanism at 16:9: agents on the left, welfare chart on the right."""
    w, h, m = 1200, 675, 28
    c = Canvas(w, h)
    run = trace['runs'][mech]
    snap, color = run[i], COLOR[mech]
    c.rect(m, 26, 16, 16, fill=color, r=3)
    c.text(m + 26, 34, NAME[mech], 22, anchor='lm', bold=True)
    c.text(w - m, 34, clock(trace, i), 13, MUTED, anchor='rm', mono=True)
    c.text(m, 58, RULE[mech], 14, MUTED)
    c.line([(m, 88), (w - m, 88)], GRID, 1)

    left_w = 600
    c.text(m, 104, 'OPEN TASKS (brighter = harder)', 10, MUTED)
    c.text(m + left_w, 104, str(len(snap['q'])), 13, TEXT, anchor='ra', mono=True)
    for k, diff in enumerate(snap['q'][:100]):
        c.rect(m + (k % 50) * 12, 124 + (k // 50) * 12, 10, 10, fill=grey(diff), r=2)

    order = sorted(trace['agents'], key=lambda a: -a['skill'])
    flashes = recent_flashes(run, i, trace)
    gap, th = 10, 112
    tw = (left_w - 3 * gap) / 4
    for k, meta in enumerate(order):
        state, progress, capital, jobs = snap['a'][meta['id']]
        tx, ty = m + (k % 4) * (tw + gap), 160 + (k // 4) * (th + gap)
        bust = state == 2
        flash = flashes.get(meta['id']) if not bust else None
        outline = None if flash is None else (PASS if flash else FAIL)
        c.rect(tx, ty, tw, th, fill=TILE_DIM if bust else TILE, outline=outline, r=8, width=2)
        c.text(tx + 12, ty + 12, agent_label(meta), 13 if trace.get('real') else 14, MUTED if bust else TEXT, mono=not trace.get('real'), bold=bool(trace.get('real')))
        c.text(tx + tw - 12, ty + 13 + (13 if trace.get('real') else 0), tag(meta), 12 if not trace.get('real') else 10, MUTED, anchor='ra')
        if bust:
            c.text(tx + tw / 2, ty + 62, 'bust', 15, MUTED, anchor='mm')
            continue
        c.rect(tx + 12, ty + 42, tw - 24, 8, fill=GRID, r=4)
        c.rect(tx + 12, ty + 42, max(8, (tw - 24) * min(1.0, capital / scale['capital'])), 8, fill=color, r=4)
        c.text(tx + 12, ty + 56, cash(trace, capital, 'capital '), 12, MUTED)
        if state == 1:
            c.rect(tx + 12, ty + 78, tw - 24, 4, fill=GRID, r=2)
            c.rect(tx + 12, ty + 78, max(4, (tw - 24) * progress), 4, fill=TEXT, r=2)
        if flash is not None:
            c.text(tx + tw - 12, ty + 96, '+ pass' if flash else 'x fail', 12, PASS if flash else FAIL, anchor='rm', bold=True)
        else:
            c.text(tx + tw - 12, ty + 96, f'{jobs} jobs', 12, MUTED, anchor='rm')
            if state == 0:
                c.text(tx + 12, ty + 96, 'idle', 12, MUTED, anchor='lm')

    done, expired, abandoned, welfare = snap['c']
    for k, (label, value) in enumerate((('completed', done), ('expired, no taker', expired), ('abandoned', abandoned))):
        cx = m + k * (left_w / 3)
        c.text(cx, 546, f'{value:.0f}', 30, TEXT, mono=True)
        c.text(cx, 586, label, 12, MUTED)

    x0, right, top, bottom = m + left_w + 44, w - m - 70, 150, 600
    c.text(x0, 104, 'WELFARE SO FAR', 10, MUTED)
    c.text(x0, 120, 'value delivered − resources burned', 12, MUTED)
    for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        y = bottom - frac * (bottom - top)
        c.line([(x0, y), (right + 60, y)], GRID, 1)
    pts = [(x0 + (right - x0) * j / (len(run) - 1), bottom - (bottom - top) * max(0.0, run[j]['c'][3]) / scale['welfare']) for j in range(0, i + 1, 2)]
    if len(pts) > 1:
        c.line(pts, color, 3)
    px, py = pts[-1]
    c.dot(px, py, 5, color, ring=SURFACE)
    c.text(px + 12, py - 14, cash(trace, welfare), 18, TEXT, anchor='lm', mono=True)
    note = trace.get('note') or f'Simulated agents, not LLMs. Seed {trace["seed"]}, one 600-tick window. Agents sorted by hidden skill, best first.'
    c.text(m, 650, note, 11, MUTED, anchor='lm')
    return c.final()


def frame(trace: dict, i: int, mechs: tuple[str, ...], scale: dict) -> Image.Image:
    if len(mechs) == 1:
        return wide_frame(trace, i, mechs[0], scale)
    width = GUTTER + len(mechs) * (PANEL_W + GUTTER)
    c = Canvas(width, HEIGHT)
    title = trace.get('title') or 'Same 12 agents, same task stream, three ways to hand out work'
    c.text(GUTTER, 26, title, 18 if len(mechs) > 1 else 16, bold=True, anchor='lm')
    c.text(width - GUTTER, 26, clock(trace, i), 13, MUTED, anchor='rm', mono=True)
    c.line([(GUTTER, 46), (width - GUTTER, 46)], GRID, 1)
    for k, mech in enumerate(mechs):
        panel(c, GUTTER + k * (PANEL_W + GUTTER), mech, trace, i, scale)
    note = trace.get('note') or f'Simulated agents, not LLMs. Seed {trace["seed"]}, one 600-tick window.'
    c.text(GUTTER, 704, note + (' Open tasks: brighter = harder.' if len(mechs) > 1 else ''), 10, MUTED, anchor='lm')
    return c.final()


def save_gif(frames: list[Image.Image], path: Path) -> None:
    # Build one palette from the last frame plus a strip of every ink, so no status colour is dropped.
    source = Image.new('RGB', (frames[-1].width, frames[-1].height + 40), SURFACE)
    source.paste(frames[-1], (0, 0))
    inks = [*COLOR.values(), PASS, FAIL, TEXT, MUTED, TILE, TILE_DIM, GRID]
    for k, ink in enumerate(inks):
        ImageDraw.Draw(source).rectangle([k * 40, frames[-1].height, k * 40 + 39, frames[-1].height + 39], fill=ink)
    palette = source.quantize(colors=128, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    quantized = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    durations = [80] * (len(quantized) - 1) + [3000]
    quantized[0].save(path, save_all=True, append_images=quantized[1:], duration=durations, loop=0, optimize=True)
    print(f'{path}  {path.stat().st_size / 1e6:.1f} MB  {len(frames)} frames')


SIM_CHARTS = [
    ('welfare_per_task', 'Welfare per task', '{:.2f}', 1),
    ('completion_rate', 'Tasks completed', '{:.0%}', 1),
    ('completion_hard', 'Hard third completed', '{:.0%}', 1),
    ('burn_per_done', 'Resource cost per completed task', '{:.2f}', 1),
    ('time_mean', 'Mean completion time (ticks)', '{:.1f}', 1),
    ('revenue_gini', 'Revenue Gini across agents', '{:.2f}', 1),
]


def results_chart(
    results: dict,
    out: Path,
    charts: list = SIM_CHARTS,
    title: str = 'Market vs. central planner, 30 seeds',
    note: str = 'Simulated agents, not LLMs. Same agents and tasks replayed under each mechanism. Bars start at zero.',
    whiskers: str = 'whiskers: 95% CI across seeds',
) -> None:
    cols, cw, ch = 3, 380, 250
    c = Canvas(GUTTER + cols * (cw + GUTTER), 96 + 2 * ch + 30)
    c.text(GUTTER, 28, title, 18, bold=True, anchor='lm')
    lx = GUTTER
    for mech in MECHANISMS:
        c.rect(lx, 52, 12, 12, fill=COLOR[mech], r=2)
        c.text(lx + 18, 58, NAME[mech], 12, TEXT, anchor='lm')
        lx += 40 + c.d.textlength(NAME[mech], font=fnt(12)) / S
    c.text(c.w - GUTTER, 58, whiskers, 11, MUTED, anchor='rm')
    for k, (key, label, fmt, mult) in enumerate(charts):
        x0, y0 = GUTTER + (k % cols) * (cw + GUTTER), 96 + (k // cols) * ch
        c.text(x0, y0, label, 13, TEXT, bold=True)
        stats = {}
        for mech in MECHANISMS:
            xs = [r[key] * mult for r in results[mech]]
            stats[mech] = (statistics.fmean(xs), 1.96 * statistics.stdev(xs) / len(xs) ** 0.5)
        top = max(m + h for m, h in stats.values()) * 1.12
        base, plot_h, bw = y0 + ch - 50, ch - 100, 56
        c.line([(x0, base), (x0 + cw - 20, base)], GRID, 1)
        for j, mech in enumerate(MECHANISMS):
            mean, half = stats[mech]
            bx = x0 + 30 + j * (bw + 50)
            bh = plot_h * mean / top
            c.rect(bx, base - bh, bw, bh + 4, fill=COLOR[mech], r=4)
            c.rect(bx, base, bw, 5, fill=SURFACE)  # square off the baseline end
            c.line([(x0, base), (x0 + cw - 20, base)], GRID, 1)
            hi, lo = base - plot_h * (mean + half) / top, base - plot_h * (mean - half) / top
            c.line([(bx + bw / 2, hi), (bx + bw / 2, lo)], TEXT, 1)
            c.line([(bx + bw / 2 - 5, hi), (bx + bw / 2 + 5, hi)], TEXT, 1)
            c.line([(bx + bw / 2 - 5, lo), (bx + bw / 2 + 5, lo)], TEXT, 1)
            c.text(bx + bw / 2, hi - 8, fmt.format(mean), 12, TEXT, anchor='mb', mono=True)
            c.text(bx + bw / 2, base + 10, NAME[mech].split()[0].replace('-weighted', '').replace('Lowest-price', 'Lowest price'), 10, MUTED, anchor='ma')
    c.text(GUTTER, c.h - 16, note, 10, MUTED, anchor='lm')
    c.final().save(out)
    print(out)


def main() -> None:
    docs = Path('docs')
    docs.mkdir(exist_ok=True)
    trace = record(Config(warmup=0, tail=0), SEED, START, LENGTH)
    (docs / 'trace.json').write_text(json.dumps(trace, separators=(',', ':')))
    scale = {
        'capital': max(a[2] for run in trace['runs'].values() for snap in run for a in snap['a']),
        'welfare': max(run[-1]['c'][3] for run in trace['runs'].values()) * 1.05,
    }
    indices = list(range(0, LENGTH, STEP)) + [LENGTH - 1]
    if '--still' in sys.argv:
        frame(trace, LENGTH // 2, MECHANISMS, scale).save(docs / 'race-mid.png')
        return
    race = [frame(trace, i, MECHANISMS, scale) for i in indices]
    save_gif(race, docs / 'race.gif')
    race[len(race) // 2].save(docs / 'race-mid.png')
    race[-1].save(docs / 'race-final.png')
    for mech in MECHANISMS:
        save_gif([frame(trace, i, (mech,), scale) for i in indices], docs / f'{mech}.gif')
    if Path('results.json').exists():
        results = json.loads(Path('results.json').read_text())['results']
        results_chart(results, docs / 'results.png')
        summary = {}
        for mech in MECHANISMS:
            summary[mech] = {}
            for key in results[mech][0]:
                xs = [r[key] for r in results[mech]]
                summary[mech][key] = [round(statistics.fmean(xs), 4), round(1.96 * statistics.stdev(xs) / len(xs) ** 0.5, 4)]
        (docs / 'summary.json').write_text(json.dumps(summary, separators=(',', ':')))


if __name__ == '__main__':
    main()
