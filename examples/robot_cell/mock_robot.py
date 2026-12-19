from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Callable

from .contracts import Command, EpisodeResult, Plan
from .robot_base import QUEUE_SIZE, QueuedRobot

log = logging.getLogger(__name__)

HZ = 30
MAX_STEP_DEG = 2.0 
HOLD_TICKS = 9          
TOLERANCE_DEG = 0.05
LIMITS = ((-150.0, 150.0),) * 5 + ((-70.0, 70.0),)
HOME = (0.0, -30.0, 65.0, -10.0, 5.0, -40.0)
# Цикл кнопки «Старт» из IDLE, когда сценарий не выбран.
DEMO_PLAN: Plan = (
    (25.0, -10.0, 40.0, 10.0, 5.0, 20.0),
    (25.0, -10.0, 40.0, 10.0, 5.0, -40.0),
    HOME,
)


def _within_limits(plan: Plan) -> bool:
    return all(lo <= v <= hi for pose in plan for v, (lo, hi) in zip(pose, LIMITS))


class MockRobot(QueuedRobot):
    START_FROM_IDLE = True

    def __init__(self, publish: Callable[[EpisodeResult], None], hz: int = HZ,
                 queue_size: int = QUEUE_SIZE):
        super().__init__(publish, queue_size)
        self._period = 1.0 / hz
        self._safety_request: str | None = None
        # Состояние ниже меняет только такт.
        self._pose = list(HOME)
        self._velocity = [0.0] * 6
        self._plan: Plan = ()
        self._index = 0
        self._hold = 0

    def set_safety(self, ok: bool) -> None:
        """Для тестов и демо: эмулировать срабатывание защиты."""
        with self._lock:
            self._safety_request = "OK" if ok else "BLOCKED"



    async def run(self) -> None:

        next_t = time.monotonic()
        while not self._closing.is_set():
            self.step(time.monotonic())
            next_t += self._period
            delay = next_t - time.monotonic()
            if delay < 0:
                next_t = time.monotonic()
                delay = 0
            await asyncio.sleep(delay)

    def step(self, now: float) -> None:
        dt = self._tick_timing(now) or self._period
        stop, commands = self._take_commands()
        with self._lock:
            safety, self._safety_request = self._safety_request, None

        if safety and safety != self._safety:
            self._safety = safety
            if safety != "OK":
                self._safety_events += 1
                if self._fsm == "RUNNING":
                    self._fsm = "PAUSED"
        if stop and self._fsm in ("RUNNING", "PAUSED"):
            self._finish(success=False)
        for command, poses in commands:
            if self._check(command):
                self._execute(command, poses)
        if self._fsm == "RUNNING":
            self._advance(dt)
        else:
            self._velocity = [0.0] * 6
        self._measure(now)

    def _execute(self, command: Command, poses: Plan | None) -> None:
        if command == "pause":
            self._fsm = "PAUSED"
        elif command == "start" and self._fsm == "PAUSED":
            self._fsm = "RUNNING"
        else:
            plan = poses if command == "run" else DEMO_PLAN
            if not _within_limits(plan):
                self.rejected += 1
                log.warning("План отклонён: позы вне допустимых пределов")
                return
            self._plan, self._index, self._hold = plan, 0, 0
            self._running_s, self._safety_events = 0.0, 0
            self._fsm = "RUNNING"

    def _advance(self, dt: float) -> None:
        self._running_s += dt
        target = self._plan[self._index]
        done = True
        for i, goal in enumerate(target):
            delta = max(-MAX_STEP_DEG, min(MAX_STEP_DEG, goal - self._pose[i]))
            self._pose[i] += delta
            self._velocity[i] = delta / self._period
            done = done and abs(goal - self._pose[i]) <= TOLERANCE_DEG
        if not done:
            return
        self._hold += 1
        if self._hold >= HOLD_TICKS:
            self._index, self._hold = self._index + 1, 0
            if self._index >= len(self._plan):
                self._finish(success=True)

    def _finish(self, success: bool) -> None:
        self._fsm, self._plan, self._index, self._hold = "IDLE", (), 0, 0
        self._publish_episode(success)

    def _measure(self, now: float) -> None:
        joints = []
        for i, deg in enumerate(self._pose):
            ma = round(120 + 25 * abs(self._velocity[i]) + 10 * math.sin(now + i))
            joints.append({"deg": round(deg, 2), "ma": ma, "c": round(31 + i + 0.5 * math.sin(now / 30), 1)})
        self._set_snapshot({"fsm": self._fsm, "safety": self._safety,
                            "hz": round(self._hz) or HZ, "joints": joints}, now)
