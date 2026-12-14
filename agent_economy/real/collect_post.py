"""Collect post-attempt signals: a second independent attempt, and a self-check of the first answer.

Before attempting a task a model's stated confidence turned out to be nearly worthless. This
asks what a model knows after it has done the work.
Usage: python3 -m agent_economy.real.collect_post --limit-usd 15
"""

from __future__ import annotations

import argparse
import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .collect import BID_MAX_TOKENS, SOLVE_MAX_TOKENS, SOLVE_PROMPT, parse_bid
from .tasks import extract, grade, make_tasks
from .venice import BudgetExceeded, Client

CHECK_PROMPT = (
    'You answered the task below, and your answer is shown after it. Check your answer. You may verify it '
    'briefly, but do not write out a full new solution.\n\n'
    'Reply with only this JSON: {{"confidence": <probability from 0 to 1 that your answer is exactly correct>}}'
    '\n\nTASK:\n{task}\n\nYOUR ANSWER: {answer}'
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit-usd', type=float, default=15.0)
    parser.add_argument('--calls', default='real/calls.jsonl')
    parser.add_argument('--out', default='real/post.jsonl')
    parser.add_argument('--per-model', type=int, default=10)
    parser.add_argument('--skip', nargs='*', default=[], help='models to make no further calls to')
    args = parser.parse_args()

    first = {}
    for line in Path(args.calls).read_text().splitlines():
        row = json.loads(line)
        if row['kind'] == 'solve' and not row['error']:
            first[(row['agent'], row['task'])] = extract(row['content'])
    agents = sorted({a for a, _ in first})
    tasks = make_tasks(max(t for _, t in first) + 1)

    out = Path(args.out)
    done, spent = set(), 0.0
    if out.exists():
        for line in out.read_text().splitlines():
            row = json.loads(line)
            spent += row['usd']
            if not row['error']:
                done.add((row['agent'], row['task'], row['kind']))
    client = Client(args.limit_usd, already_spent=spent)
    lock, stop = threading.Lock(), threading.Event()

    def run(agent: str, task, kind: str) -> None:
        if stop.is_set():
            return
        if kind == 'solve2':
            prompt, cap = SOLVE_PROMPT.format(task=task.prompt), SOLVE_MAX_TOKENS
        else:
            prompt, cap = CHECK_PROMPT.format(task=task.prompt, answer=first[(agent, task.id)]), BID_MAX_TOKENS
        try:
            result = client.chat(agent, prompt, cap)
        except BudgetExceeded as err:
            if not stop.is_set():
                print(f'STOP: {err}', flush=True)
            stop.set()
            return
        if result['error'] and 'http 402' in str(result['error']):
            if not stop.is_set():
                print('STOP: the account is out of balance', flush=True)
            stop.set()
            return
        row = {'agent': agent, 'task': task.id, 'kind': kind, **result, 'content': result['content'][-1500:]}
        if kind == 'solve2':
            row['answer'], row['correct'] = extract(result['content']), grade(task, result['content'])
        else:
            row['confidence'] = parse_bid(result['content'])[0]
        with lock:
            with out.open('a') as f:
                f.write(json.dumps(row) + '\n')

    jobs = [(a, t, 'solve2') for t in tasks for a in agents if (a, t.id, 'solve2') not in done]
    # A self-check only makes sense when the first attempt produced an answer at all.
    jobs += [(a, t, 'check') for t in tasks for a in agents if first.get((a, t.id)) and (a, t.id, 'check') not in done]
    jobs = [j for j in jobs if j[0] not in args.skip]
    print(f'{len(jobs)} calls to make, ${spent:.2f} already spent, cap ${args.limit_usd:.2f}', flush=True)
    pools = {a: ThreadPoolExecutor(args.per_model) for a in agents}
    futures = [pools[a].submit(run, a, t, k) for a, t, k in jobs]
    for k, future in enumerate(as_completed(futures)):
        future.result()
        if k % 400 == 399:
            print(f'{k + 1}/{len(jobs)} calls, ${client.spent:.2f} spent', flush=True)
    for pool in pools.values():
        pool.shutdown()
    print(f'done: ${client.spent:.2f} spent in total', flush=True)


if __name__ == '__main__':
    main()
