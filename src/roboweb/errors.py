"""Ожидаемые ошибки обработчиков. Формат ответа определён в docs/api.md."""


class HTTPError(Exception):
    status: int
    message: str

    def __init__(self, status: int, message: str):
        # TODO(1): Сохранить публичные поля и инициализировать Exception.
        raise NotImplementedError
