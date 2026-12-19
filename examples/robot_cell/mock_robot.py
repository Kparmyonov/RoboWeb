"""RoboWeb · участник 3. Учебный шаблон."""
from __future__ import annotations


class MockRobot:

    def snapshot(self):
        # TODO(3): Совместимый с RobotAdapter снимок без импортов LeRobot.
        raise NotImplementedError

    def submit(self, command, poses=None):
        # TODO(3): Эмулировать переходы, паузу и stop.
        raise NotImplementedError

    async def run(self):
        # TODO(3): Тактировать демо, генерировать эпизоды.
        raise NotImplementedError

