"""RoboWeb · участник 3. Последний JPEG каждой камеры и раздача MJPEG."""
from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

NAMES = ("overhead", "wrist")
STREAM_FPS = 15


def part(jpeg: bytes) -> bytes:
    head = b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpeg)
    return head + jpeg + b"\r\n"


class CameraHub:

    def __init__(self, names=NAMES, encoder: Callable[[object], bytes] | None = None,
                 fps: int = STREAM_FPS):
        self.names = tuple(names)
        self._encoder = encoder
        self._interval = 1.0 / fps
        self._lock = threading.Lock()
        self._latest: dict[str, tuple[int, bytes]] = {}
        self._busy: set[str] = set()
        self._closed = False
        self._pool = ThreadPoolExecutor(1, thread_name_prefix="jpeg") if encoder else None

    def publish(self, name, frame):
        if name not in self.names:
            raise KeyError(name)
        if isinstance(frame, (bytes, bytearray, memoryview)):
            self._store(name, bytes(frame))
            return
        if self._pool is None:
            raise TypeError("Для сырых кадров нужен encoder")
        with self._lock:
            if self._closed or name in self._busy:
                return
            self._busy.add(name)
        try:
            self._pool.submit(self._encode, name, frame)
        except RuntimeError:
            with self._lock:
                self._busy.discard(name)

    def _encode(self, name, frame):
        try:
            self._store(name, self._encoder(frame))
        except Exception:
            log.exception("Не удалось закодировать кадр %s", name)
        finally:
            with self._lock:
                self._busy.discard(name)

    def _store(self, name, jpeg: bytes):
        with self._lock:
            if self._closed:
                return
            seq = self._latest.get(name, (0, b""))[0] + 1
            self._latest[name] = (seq, jpeg)

    def latest(self, name) -> tuple[int, bytes] | None:
        with self._lock:
            return self._latest.get(name)

    async def stream(self, name):
        if name not in self.names:
            raise KeyError(name)
        sent = 0
        while not self._closed:
            frame = self.latest(name)
            if frame is not None and frame[0] != sent:
                sent = frame[0]
                yield part(frame[1])
            await asyncio.sleep(self._interval)

    async def close(self) -> None:
        with self._lock:
            self._closed = True
        if self._pool is not None:
            await asyncio.to_thread(self._pool.shutdown, wait=True, cancel_futures=True)
