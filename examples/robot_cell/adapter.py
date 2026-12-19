"""RoboWeb · участник 3. Учебный шаблон."""
from __future__ import annotations
from collections.abc import Callable

from .contracts import Command, Decision, EpisodeResult, Plan, Snapshot


class RobotAdapter:
    def __init__(self, publish: Callable[[EpisodeResult], None]):
        # TODO(3): Сохранить канал событий. Подключение ресурсов отложить до run.
        raise NotImplementedError

    def snapshot(self) -> Snapshot | None:
        # TODO(3): Вернуть копию последних данных без чтения USB.
        raise NotImplementedError

    def submit(self, command: Command, poses: Plan | None = None) -> Decision:
        # TODO(3): Ограниченная очередь, отдельный приоритетный stop.
        raise NotImplementedError

    def on_cycle(self, state):
        # TODO(3): Встроить в so101_cell, обработать команды через FSM и защиту, без ожидания сети.
        raise NotImplementedError

    async def close(self) -> None:
        # TODO(3): Остановить фоновые задачи и освободить ресурсы.
        raise NotImplementedError

    async def run(self) -> None:
        # TODO(3): Связать on_cycle с контроллером после изучения so101_cell.
        raise NotImplementedError
