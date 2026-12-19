from __future__ import annotations

import copy
import logging
import threading
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime

from .contracts import Command, Decision, EpisodeResult, Plan, Snapshot
from .plan import checked_plan

log = logging.getLogger(__name__)

QUEUE_SIZE = 8


class QueuedRobot:
    START_FROM_IDLE = True

    def __init__(self, publish: Callable[[EpisodeResult], None], queue_size: int = QUEUE_SIZE):
        self._publish = publish
        self._queue_size = queue_size
        self._lock = threading.Lock()
        self._pending: deque[tuple[Command, Plan | None]] = deque()
        self._stop_requested = False
        self._closing = threading.Event()
        self._snapshot: Snapshot | None = None

        self._fsm = "IDLE"
        self._safety = "OK"
        self._running_s = 0.0
        self._safety_events = 0
        self._hz = 0.0
        self._last_tick: float | None = None
        self.rejected = 0
        self.max_interval = 0.0



    def snapshot(self) -> Snapshot | None:
        with self._lock:
            return copy.deepcopy(self._snapshot)

    def submit(self, command: Command, poses: Plan | None = None) -> Decision:
        if command == "stop":
            with self._lock:
                self._stop_requested = True
                self._pending.clear()
            return "accepted"
        if command not in ("start", "pause", "run"):
            return "conflict"
        if command == "run":
            try:
                poses = checked_plan(poses)
            except ValueError:
                return "conflict"
        elif poses is not None:
            return "conflict"
        with self._lock:
            if self._closing.is_set() or self._snapshot is None:
                return "unavailable"
            state = self._snapshot["state"]
            if not self._allowed(command, state["fsm"], state["safety"]):
                return "conflict"
            if len(self._pending) >= self._queue_size:
                return "unavailable"
            self._pending.append((command, poses))
        return "accepted"

    async def close(self) -> None:
        self._closing.set()
        with self._lock:
            self._pending.clear()


    def _allowed(self, command: Command, fsm: str, safety: str) -> bool:
        if command == "pause":
            return fsm == "RUNNING"
        if safety != "OK":
            return False
        if command == "start":
            return fsm == "PAUSED" or (self.START_FROM_IDLE and fsm == "IDLE")
        return fsm == "IDLE"                   # run

    def _take_commands(self) -> tuple[bool, list[tuple[Command, Plan | None]]]:
        with self._lock:
            stop, self._stop_requested = self._stop_requested, False
            commands = list(self._pending)
            self._pending.clear()
        return stop, commands

    def _check(self, command: Command) -> bool:
        if self._allowed(command, self._fsm, self._safety):
            return True
        self.rejected += 1
        log.warning("Команда %s отклонена в состоянии %s/%s", command, self._fsm, self._safety)
        return False

    def _tick_timing(self, now: float) -> float | None:
        last, self._last_tick = self._last_tick, now
        if last is None:
            return None
        dt = now - last
        self.max_interval = max(self.max_interval, dt)
        rate = 1.0 / max(dt, 1e-6)
        self._hz = rate if self._hz == 0 else 0.9 * self._hz + 0.1 * rate
        return dt

    def _set_snapshot(self, state: dict, now: float) -> None:
        snap: Snapshot = {"sampled_at": now, "state": state}
        with self._lock:
            self._snapshot = snap

    def _publish_episode(self, success: bool) -> None:
        result: EpisodeResult = {
            "at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "success": success,
            "duration": round(self._running_s, 2),
            "safety_events": self._safety_events,
        }
        try:
            self._publish(result)
        except Exception:
            log.exception("Не удалось передать итог цикла")
