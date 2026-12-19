"""RoboWeb · участник 3. Учебный шаблон."""
from __future__ import annotations
from collections.abc import Callable

from .contracts import Command, Decision, EpisodeResult, Plan, Snapshot


class MockRobot:
    def __init__(self, publish: Callable[[EpisodeResult], None]):
        # TODO(3): Сохранить канал событий. Подключение ресурсов отложить до run.
        raise NotImplementedError

    def snapshot(self) -> Snapshot | None:
        # TODO(3): Совместимый с RobotAdapter снимок без импортов LeRobot.
        raise NotImplementedError

    def submit(self, command: Command, poses: Plan | None = None) -> Decision:
        # TODO(3): Эмулировать переходы, паузу и stop.
        raise NotImplementedError

    async def run(self) -> None:
        # TODO(3): Тактировать демо, генерировать эпизоды.
        raise NotImplementedError

    async def close(self) -> None:
        # TODO(3): Завершить цикл. Повторный вызов допустим.
        raise NotImplementedError
