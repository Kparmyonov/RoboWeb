from __future__ import annotations

import asyncio
import json
import time

MAX_AGE_S = 2.0
INTERVAL_S = 0.1
KEEPALIVE_S = 5.0


def encode(state: dict) -> bytes:
    data = json.dumps(state, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return b"data: " + data.encode("utf-8") + b"\n\n"


async def events(robot, interval: float = INTERVAL_S, max_age: float = MAX_AGE_S,
                 keepalive: float = KEEPALIVE_S):
    last_sample = None
    last_sent = time.monotonic()
    next_t = time.monotonic()
    while True:
        snap = robot.snapshot()
        now = time.monotonic()
        if (snap is not None and snap["sampled_at"] != last_sample
                and now - snap["sampled_at"] < max_age):
            last_sample = snap["sampled_at"]
            last_sent = now
            yield encode(snap["state"])
        elif now - last_sent >= keepalive:
            last_sent = now
            yield b": keepalive\n\n"
        next_t += interval
        delay = next_t - time.monotonic()
        if delay < 0:
            next_t = time.monotonic()
            delay = 0
        await asyncio.sleep(delay)
