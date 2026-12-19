"""RoboWeb · участник 2. Учебный шаблон."""
from __future__ import annotations
from .contracts import EpisodeResult, Plan, Robot, Snapshot


def register_storage(app, store: Store, robot: Robot):
    # TODO(2): Регистрация CRUD из docs/api.md. Блокирующие операции в sync handlers.
    raise NotImplementedError

class Store:

    def capture(self, name: str, snapshot: Snapshot | None) -> dict:
        # TODO(2): Проверить свежесть, сохранить 6 положений.
        raise NotImplementedError

    def create_scenario(self, name: str, pose_ids: list[int]) -> dict:
        # TODO(2): Проверить ссылки, порядок и повторы.
        raise NotImplementedError

    def resolve(self, id: int) -> Plan:
        # TODO(2): Получить неизменяемую последовательность поз для запуска.
        raise NotImplementedError

    def record(self, episode: EpisodeResult) -> None:
        # TODO(2): Записать итог цикла вне управления.
        raise NotImplementedError

    def __init__(self, db):
        # TODO(2): Привязать Database и подготовить таблицы до старта сервера.
        raise NotImplementedError

    def list_poses(self) -> list[dict]:
        # TODO(2): Сериализовать записи согласно docs/api.md.
        raise NotImplementedError

    def delete_pose(self, id: int) -> None:
        # TODO(2): Проверить ссылки и удалить в одной транзакции.
        raise NotImplementedError

    def list_scenarios(self) -> list[dict]:
        # TODO(2): Сохранить порядок и повторы pose_ids.
        raise NotImplementedError

    def list_episodes(self) -> list[dict]:
        # TODO(2): Вернуть сначала новые эпизоды.
        raise NotImplementedError
