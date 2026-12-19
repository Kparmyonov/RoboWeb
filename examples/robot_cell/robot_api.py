"""RoboWeb · участник 3. Учебный шаблон."""
from __future__ import annotations
from .contracts import Robot


def register_robot(app, robot: Robot, store, cameras):
    # TODO(3): Замыкания для маршрутов из docs/api.md передают зависимости явно.
    raise NotImplementedError

async def control(request, action, *, robot: Robot, guard):
    # TODO(3): Для stop обновить guard. Проверить команду и состояние, вернуть 202 только после принятия.
    raise NotImplementedError

def run_scenario(request, id: int, *, robot: Robot, store, guard):
    # TODO(3): Сверить guard до и после store.resolve. Не держать блокировку при чтении.
    raise NotImplementedError

