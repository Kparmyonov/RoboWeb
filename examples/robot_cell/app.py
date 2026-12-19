from __future__ import annotations

import argparse
import asyncio
import logging
import threading
from pathlib import Path

from roboweb import middleware
from roboweb.app import App
from roboweb.orm.database import Database
from roboweb.server import static_route

from .adapter import SLOW_DEG_S, RobotAdapter, jpeg_encoder
from .cameras import CameraHub
from .events import EpisodeQueue, consume_episodes, publish_episode
from .mock_robot import MockRobot
from .robot_api import register_robot
from .storage_api import Store, register_storage

log = logging.getLogger(__name__)

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
MOCK_FRAMES = HERE / "mock_frames"
STATIC_PATHS = ("/", "/style.css", "/app.js")
ROBOT_CLOSE_S = 3.0
CONSUMER_JOIN_S = 5.0
MOCK_CAMERA_FPS = 10


def build_app(robot, store, cameras, episode_queue):
    app = App()
    for wrapper in (middleware.access_log, middleware.errors, middleware.local_only,
                    middleware.timeout):
        app.middleware(wrapper)

    register_storage(app, store, robot)
    guard = register_robot(app, robot, store, cameras)

    def static(path):
        def handler(request):
            return static_route(path, STATIC)
        return handler

    for path in STATIC_PATHS:
        app.get(path)(static(path))

    stop_event = threading.Event()
    held = {"task": None, "thread": None}

    def task_done(task: asyncio.Task):
        if not task.cancelled() and task.exception() is not None:
            log.error("Цикл робота завершился с ошибкой", exc_info=task.exception())

    async def startup():
        thread = threading.Thread(target=consume_episodes, name="episodes",
                                  args=(episode_queue, store, stop_event))
        thread.start()
        held["thread"] = thread
        task = asyncio.create_task(robot.run(), name="robot")
        task.add_done_callback(task_done)
        held["task"] = task

    async def shutdown():
        guard.close()
        try:
            await robot.close()
        except Exception:
            log.exception("robot.close() завершился с ошибкой")
        task = held["task"]
        if task is not None and not task.done():
            # asyncio.wait не поднимает исключение задачи: его уже записал task_done.
            await asyncio.wait([task], timeout=ROBOT_CLOSE_S)
            if not task.done():
                log.error("Цикл робота не остановился за %.1f с, отменяю", ROBOT_CLOSE_S)
                task.cancel()
        try:
            await cameras.close()
        except Exception:
            log.exception("CameraHub.close() завершился с ошибкой")
        stop_event.set()
        thread = held["thread"]
        if thread is not None:
            await asyncio.to_thread(thread.join, CONSUMER_JOIN_S)
            if thread.is_alive():
                log.error("Поток записи эпизодов не завершился за %.1f с", CONSUMER_JOIN_S)

    app.on_startup(startup)
    app.on_shutdown(shutdown)
    return app


def add_mock_cameras(app, cameras, frames_dir=MOCK_FRAMES, fps=MOCK_CAMERA_FPS):
    frames = {name: (frames_dir / f"{name}.jpg").read_bytes() for name in cameras.names}
    held = {}

    async def feed():
        while True:
            for name, jpeg in frames.items():
                cameras.publish(name, jpeg)
            await asyncio.sleep(1.0 / fps)

    async def startup():
        held["task"] = asyncio.create_task(feed(), name="mock-cameras")

    async def shutdown():
        task = held.get("task")
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    app.on_startup(startup)
    app.on_shutdown(shutdown)


def main(argv=None):
    parser = argparse.ArgumentParser(description="RoboWeb · пульт SO-101 (только 127.0.0.1:8080)")
    parser.add_argument("--robot", choices=("mock", "so101"), default="mock",
                        help="so101 — реальный стенд через so101_cell; явный выбор")
    parser.add_argument("--db", help="файл SQLite (по умолчанию свой для mock и для so101)")
    parser.add_argument("--cell-config", help="cell.yaml для so101 (по умолчанию из so101_cell)")
    parser.add_argument("--speed", type=float, default=SLOW_DEG_S,
                        help="скорость переездов, °/с (не выше fsm.move_speed)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if args.speed <= 0:
        parser.error("--speed должен быть положительным")

    episode_queue = EpisodeQueue(maxsize=100)

    def publish(result):
        publish_episode(episode_queue, result)

    if args.robot == "so101":
        # Позы из демо-базы не относятся к стенду: отдельная база по умолчанию.
        db = args.db or "roboweb-so101.sqlite3"
        cameras = CameraHub(encoder=jpeg_encoder())
        robot = RobotAdapter(publish, cameras=cameras, config_path=args.cell_config,
                             speed=args.speed)
    else:
        db = args.db or "roboweb.sqlite3"
        cameras = CameraHub()
        robot = MockRobot(publish)
    store = Store(Database(db))
    app = build_app(robot, store, cameras, episode_queue)
    if args.robot == "mock":
        add_mock_cameras(app, cameras)
    app.run(host="127.0.0.1", port=8080)


if __name__ == "__main__":
    main()
