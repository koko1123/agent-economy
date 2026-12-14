"""Minimal Venice chat client with a hard spend cap. Standard library only.

The key is read from the environment, or from a KEY=VALUE env file, and is never logged.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = 'https://api.venice.ai/api/v1'
ENV_FILE = Path(os.environ.get('VENICE_ENV_FILE', Path(__file__).resolve().parents[3] / 'lean-explain' / '.env.local'))
RETRY_STATUS = {429, 500, 502, 503, 504}


class BudgetExceeded(RuntimeError):
    pass


def api_key() -> str:
    key = os.environ.get('VENICE_API_KEY')
    if not key and ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            name, _, value = line.partition('=')
            if name.strip() == 'VENICE_API_KEY':
                key = value.strip().strip('\'"')
    if not key:
        raise RuntimeError('VENICE_API_KEY is not set and was not found in the env file')
    return key


def prices() -> dict[str, tuple[float, float]]:
    """USD per million input and output tokens, for every Venice text model."""
    with urllib.request.urlopen(f'{BASE_URL}/models', timeout=30) as response:
        models = json.load(response)['data']
    out = {}
    for model in models:
        pricing = model.get('model_spec', {}).get('pricing', {})
        if 'input' in pricing and 'output' in pricing:
            out[model['id']] = (pricing['input']['usd'], pricing['output']['usd'])
    return out


class Client:
    def __init__(self, limit_usd: float, already_spent: float = 0.0):
        self.key = api_key()
        self.prices = prices()
        self.limit = limit_usd
        self.spent = already_spent
        self.lock = threading.Lock()

    def worst_case(self, model: str, prompt_chars: int, max_tokens: int) -> float:
        p_in, p_out = self.prices[model]
        return (prompt_chars / 2 * p_in + max_tokens * p_out) / 1e6

    def chat(self, model: str, prompt: str, max_tokens: int, extra: dict | None = None) -> dict:
        """One completion. Returns content, token counts, cost and latency, or an error string."""
        with self.lock:
            reserve = self.worst_case(model, len(prompt), max_tokens)
            if self.spent + reserve > self.limit:
                raise BudgetExceeded(f'spent ${self.spent:.2f}; next call could exceed ${self.limit:.2f}')
            self.spent += reserve  # reserve the worst case, settle to the real cost below
        body = {
            'model': model,
            'messages': [{'role': 'user', 'content': prompt}],
            'max_tokens': max_tokens,
            'venice_parameters': {'include_venice_system_prompt': False, **(extra or {})},
        }
        request = urllib.request.Request(
            f'{BASE_URL}/chat/completions',
            data=json.dumps(body).encode(),
            headers={'Authorization': f'Bearer {self.key}', 'Content-Type': 'application/json'},
        )
        result = {'content': '', 'in': 0, 'out': 0, 'usd': 0.0, 'seconds': 0.0, 'error': None, 'finish': None, 'tries': 0}
        started = time.time()
        for attempt in range(5):
            result['tries'] = attempt + 1
            try:
                with urllib.request.urlopen(request, timeout=240) as response:
                    data = json.load(response)
                usage = data.get('usage') or {}
                choice = data['choices'][0]
                result.update(
                    content=choice['message'].get('content') or '',
                    finish=choice.get('finish_reason'),
                    **{'in': usage.get('prompt_tokens', 0), 'out': usage.get('completion_tokens', 0)},
                )
                result['error'] = None
                break
            except urllib.error.HTTPError as err:
                result['error'] = f'http {err.code}: {err.read()[:200].decode(errors="replace")}'
                if err.code not in RETRY_STATUS:
                    break
            except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError, ConnectionError) as err:
                result['error'] = f'{type(err).__name__}: {err}'[:200]
            time.sleep(2 ** attempt)
        result['seconds'] = round(time.time() - started, 2)
        p_in, p_out = self.prices[model]
        result['usd'] = (result['in'] * p_in + result['out'] * p_out) / 1e6
        with self.lock:
            self.spent += result['usd'] - reserve
        return result
