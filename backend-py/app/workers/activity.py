"""Tracks when spans last arrived, so periodic jobs can stay off the database while idle.

Serverless Postgres bills (or meters) the time it is awake; polling it every
minute with nothing to process would keep it awake permanently.
"""

import time

IDLE_AFTER_S = 10 * 60

_last_span_at = time.monotonic()


def mark_active() -> None:
    global _last_span_at
    _last_span_at = time.monotonic()


def is_idle() -> bool:
    return time.monotonic() - _last_span_at > IDLE_AFTER_S
