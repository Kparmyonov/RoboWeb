"""RoboWeb · участник 3. Передача итогов циклов из такта в Store."""
from __future__ import annotations

import logging
import queue as queue_module
import threading

from .contracts import EpisodeResult

log = logging.getLogger(__name__)


class EpisodeQueue(queue_module.Queue):

    def __init__(self, maxsize: int = 100):
        super().__init__(maxsize)
        self._drop_lock = threading.Lock()
        self.dropped = 0

    def count_drop(self) -> None:
        with self._drop_lock:
            self.dropped += 1


def publish_episode(queue, result: EpisodeResult) -> None:
    try:
        queue.put_nowait(result)
    except queue_module.Full:
        count = getattr(queue, "count_drop", None)
        if count is not None:
            count()


def consume_episodes(queue, store, stop_event, poll_s=0.1):
    reported = 0

    def write(result):
        try:
            store.record(result)
        except Exception:
            log.exception("Не удалось записать эпизод %r", result)

    while not stop_event.is_set():
        try:
            write(queue.get(timeout=poll_s))
        except queue_module.Empty:
            pass
        dropped = getattr(queue, "dropped", 0)
        if dropped != reported:
            log.warning("Очередь эпизодов переполнена, потеряно всего: %d", dropped)
            reported = dropped
    while True:
        try:
            write(queue.get_nowait())
        except queue_module.Empty:
            break
    dropped = getattr(queue, "dropped", 0)
    if dropped != reported:
        log.warning("Очередь эпизодов переполнена, потеряно всего: %d", dropped)
