"""RoboWeb · участник 3. Учебный шаблон."""
from __future__ import annotations


class CameraHub:

    def publish(self, name, frame):
        # TODO(3): Брать кадры из существующего захвата, JPEG в рабочем потоке.
        raise NotImplementedError

    async def stream(self, name):
        # TODO(3): Асинхронный генератор multipart MJPEG. Последний кадр для всех клиентов.
        raise NotImplementedError

    async def close(self) -> None:
        # TODO(3): Завершить кодирование и потоки, не закрывать чужие камеры.
        raise NotImplementedError
