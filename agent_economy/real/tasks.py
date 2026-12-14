"""Procedurally generated tasks with exact answers, so the evaluator is a string compare.

Three task types, each with a difficulty in [0.1, 0.9] that sets its size. Generation is
seeded, so the same task set can be rebuilt anywhere.
"""

from __future__ import annotations

import random
import string
from dataclasses import dataclass

TYPES = ('arith', 'trace', 'string')


@dataclass(frozen=True)
class RealTask:
    id: int
    type: str
    difficulty: float
    prompt: str
    answer: str


def arith(rng: random.Random, d: float) -> tuple[str, str]:
    def build(ops: int) -> str:
        if ops == 0:
            return str(rng.randint(2, 99))
        left = rng.randint(0, ops - 1)
        a, b = build(left), build(ops - 1 - left)
        op = rng.choice('+-*' if ops < 4 else '+-+-*')
        return f'({a} {op} {b})'

    expr = build(3 + round(d * 20))
    modulus = rng.choice((9973, 10007, 7919))
    return (
        f'Compute the exact value of the following integer expression, then give its remainder '
        f'modulo {modulus} (a non-negative integer below {modulus}).\n\n{expr}',
        str(eval(expr) % modulus),  # noqa: S307 - expression is built above from digits and + - * only
    )


def trace(rng: random.Random, d: float) -> tuple[str, str]:
    n = 4 + round(d * 26)
    a0, b0 = rng.randint(1, 9), rng.randint(1, 9)
    m1, m2 = rng.choice((2, 3)), rng.choice((3, 4, 5))
    k1, k2, k3 = rng.randint(2, 7), rng.randint(1, 9), rng.randint(2, 5)
    mod = rng.choice((97, 101, 89))
    code = (
        f'a, b = {a0}, {b0}\n'
        f'for i in range({n}):\n'
        f'    if (a + i) % {m1} == 0:\n'
        f'        a = (a * {k1} + b) % {mod}\n'
        f'    elif b % {m2} == 1:\n'
        f'        b = b + a - {k2}\n'
        f'    else:\n'
        f'        a, b = b % {mod}, a + {k3} * i\n'
        f'print(a * 1000 + b % 1000)\n'
    )
    scope: dict = {}
    out: list = []
    exec(code.replace('print(', 'out.append('), {'out': out}, scope)  # noqa: S102 - code is built above
    return f'What does this Python program print? Trace it by hand.\n\n{code}', str(out[0])


def string_ops(rng: random.Random, d: float) -> tuple[str, str]:
    word = ''.join(rng.choice(string.ascii_lowercase) for _ in range(rng.randint(8, 11)))
    s, steps = word, []
    for _ in range(2 + round(d * 11)):
        kind = rng.choice(('reverse', 'rotate', 'swap', 'shift', 'delete', 'double'))
        if kind == 'reverse':
            s = s[::-1]
            steps.append('Reverse the string.')
        elif kind == 'rotate':
            r = rng.randint(1, len(s) - 1)
            s = s[r:] + s[:r]
            steps.append(f'Move the first {r} characters to the end.')
        elif kind == 'swap':
            i, j = rng.sample(range(len(s)), 2)
            chars = list(s)
            chars[i], chars[j] = chars[j], chars[i]
            s = ''.join(chars)
            steps.append(f'Swap the characters at positions {i + 1} and {j + 1} (1-indexed).')
        elif kind == 'shift':
            k = rng.randint(1, 5)
            s = ''.join(chr((ord(ch) - 97 + k) % 26 + 97) for ch in s)
            steps.append(f'Replace every letter with the letter {k} places later in the alphabet, wrapping z to a.')
        elif kind == 'delete' and len(s) > 6:
            i = rng.randrange(len(s))
            s = s[:i] + s[i + 1:]
            steps.append(f'Delete the character at position {i + 1} (1-indexed).')
        else:
            i = rng.randrange(len(s))
            s = s[:i] + s[i] + s[i:]
            steps.append(f'Duplicate the character at position {i + 1} (1-indexed), so it appears twice in a row.')
    listed = '\n'.join(f'{k + 1}. {step}' for k, step in enumerate(steps))
    return f'Start with the string "{word}". Apply these steps in order and give the final string.\n\n{listed}', s


GENERATORS = {'arith': arith, 'trace': trace, 'string': string_ops}


def make_tasks(n: int, seed: int = 0) -> list[RealTask]:
    rng = random.Random(f'real-tasks-{seed}')
    tasks = []
    for i in range(n):
        kind = TYPES[i % len(TYPES)]
        difficulty = round(rng.uniform(0.1, 0.9), 3)
        prompt, answer = GENERATORS[kind](rng, difficulty)
        tasks.append(RealTask(i, kind, difficulty, prompt, answer))
    return tasks


def normalize(text: str) -> str:
    return text.strip().strip('`"\'*. ').replace(',', '').lower()


def extract(response: str) -> str | None:
    """Whatever follows the last 'ANSWER:' in the response, normalized, or None if there is none."""
    marker = response.upper().rfind('ANSWER:')
    if marker < 0:
        return None
    lines = response[marker + 7:].strip().splitlines()
    return normalize(lines[0]) if lines else None


def grade(task: RealTask, response: str) -> bool:
    """Exact match on the extracted answer."""
    return extract(response) == normalize(task.answer)
