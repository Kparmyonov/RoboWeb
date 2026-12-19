"""RoboWeb · участник 3. Учебный шаблон."""
from __future__ import annotations


class RobotAdapter:

    def snapshot(self) -> dict:
        # TODO(3): Вернуть копию последних данных без чтения USB.
        raise NotImplementedError

    def submit(self, command, poses=None):
        # TODO(3): Ограниченная очередь, отдельный приоритетный stop.
        raise NotImplementedError

    def on_cycle(self, state):
        # TODO(3): Встроить в so101_cell, обработать команды через FSM и защиту, без ожидания сети.
        raise NotImplementedError

    def close(self):
        # TODO(3): Остановить фоновые задачи и освободить ресурсы.
        raise NotImplementedError

