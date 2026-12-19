"""RoboWeb · участник 3. Учебный шаблон."""
from __future__ import annotations


def register_robot(app, robot, store, cameras):
    # TODO(3): Зарегистрировать маршруты участника 3 из docs/api.md.
    raise NotImplementedError

async def control(request, action):
    # TODO(3): Проверить команду и состояние, вернуть 202 только после принятия.
    raise NotImplementedError

def run_scenario(request, id):
    # TODO(3): store.resolve и robot.submit без прямой записи приводов.
    raise NotImplementedError

