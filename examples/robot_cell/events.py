"""RoboWeb · участник 3. Учебный шаблон."""
from __future__ import annotations
from .contracts import EpisodeResult


def publish_episode(queue, result: EpisodeResult) -> None:
    # TODO(3): Передать событие без блокировки цикла.
    raise NotImplementedError

def consume_episodes(queue, store, stop_event):
    # TODO(3): Фоновая запись, логирование ошибок.
    raise NotImplementedError

