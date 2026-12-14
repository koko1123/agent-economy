"""Collect the agent-by-task matrix: every agent bids on and attempts every task, once.

Each row is a real model call. Results append to a JSONL file, so a run can be resumed.
Usage: python3 -m agent_economy.real.collect --tasks 240 --limit-usd 60
"""

from __future__ import annotations

import argparse
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .tasks import grade, make_tasks
from .venice import BudgetExceeded, Client

AGENTS = [
    'llama-3.2-3b',
    'mistral-small-3-2-24b-instruct',
    'google-gemma-3-27b-it',
    'openai-gpt-4o-mini-2024-07-18',
    'llama-3.3-70b',
    'deepseek-v4-flash',
    'openai-gpt-oss-120b',
    'claude-haiku-5-5',
    'openai-gpt-6-luna',
    'gemini-3-8-flash',
    'claude-sonnet-5-5',
    'claude-opus-5-5',
]

BID_MAX_TOKENS, SOLVE_MAX_TOKENS = 1200, 3000  # output caps, the same for every agent

BID_PROMPT = (
    'You are one of several AI agents bidding for a task. If you win, you must answer it, and you are paid '
    'only if your final answer is exactly correct. Do NOT solve the task now. Judge how likely you are to get '
    'it exactly right and how much output you would need.\n\n'
    'Reply with only this JSON: {{"confidence": <probability from 0 to 1>, "tokens": <output tokens you expect '
    'to use, including any reasoning>}}\n\nTASK:\n{task}'
)
SOLVE_PROMPT = (
    '{task}\n\nWork carefully. You may show brief working, then finish with a final line in exactly this form:\n'
    'ANSWER: <your answer>'
)


def parse_bid(content: str) -> tuple[float | None, int | None]:
    confidence = re.search(r'"confidence"\s*:\s*([0-9.]+)', content)
    tokens = re.search(r'"tokens"\s*:\s*([0-9]+)', content)
    try:
        c = min(1.0, max(0.0, float(confidence.group(1)))) if confidence else None
    except ValueError:
        c = None
    return c, int(tokens.group(1)) if tokens else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--tasks', type=int, default=180)
    parser.add_argument('--limit-usd', type=float, default=60.0)
    parser.add_argument('--out', default='real/calls.jsonl')
    parser.add_argument('--agents', nargs='*', default=AGENTS)
    parser.add_argument('--per-model', type=int, default=6, help='concurrent calls per model')
    args = parser.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    done, spent = set(), 0.0
    if out.exists():
        for line in out.read_text().splitlines():
            row = json.loads(line)
            spent += row['usd']
            if not row['error']:
                done.add((row['agent'], row['task'], row['kind']))
    client = Client(args.limit_usd, already_spent=spent)
    tasks = make_tasks(args.tasks)
    lock = threading.Lock()
    stop = threading.Event()

    def run(agent: str, task, kind: str) -> None:
        if stop.is_set():
            return
        prompt = (BID_PROMPT if kind == 'bid' else SOLVE_PROMPT).format(task=task.prompt)
        try:
            result = client.chat(agent, prompt, BID_MAX_TOKENS if kind == 'bid' else SOLVE_MAX_TOKENS)
        except BudgetExceeded as err:
            if not stop.is_set():
                print(f'STOP: {err}', flush=True)
            stop.set()
            return
        row = {'agent': agent, 'task': task.id, 'kind': kind, **result, 'content': result['content'][-1500:]}
        if kind == 'bid':
            row['confidence'], row['est_tokens'] = parse_bid(result['content'])
        else:
            row['correct'] = grade(task, result['content'])
        with lock:
            with out.open('a') as f:
                f.write(json.dumps(row) + '\n')

    jobs = [(a, t, k) for t in tasks for a in args.agents for k in ('bid', 'solve') if (a, t.id, k) not in done]
    print(f'{len(jobs)} calls to make, ${spent:.2f} already spent, cap ${args.limit_usd:.2f}', flush=True)
    # One pool per model, so a slow model only delays itself.
    pools = {a: ThreadPoolExecutor(args.per_model) for a in args.agents}
    futures = [pools[a].submit(run, a, t, k) for a, t, k in jobs]
    for k, future in enumerate(as_completed(futures)):
        future.result()
        if k % 300 == 299:
            print(f'{k + 1}/{len(jobs)} calls, ${client.spent:.2f} spent', flush=True)
    for pool in pools.values():
        pool.shutdown()
    print(f'done: ${client.spent:.2f} spent in total', flush=True)


if __name__ == '__main__':
    main()
