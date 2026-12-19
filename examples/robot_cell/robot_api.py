from __future__ import annotations

import threading
import time

from roboweb.errors import HTTPError
from roboweb.response import JSONResponse
from roboweb.streaming import StreamingResponse

from .contracts import ConflictError, Robot, UnavailableError
from .plan import checked_plan
from .telemetry import MAX_AGE_S, events

ACTIONS = ("start", "pause", "stop")
STATUS = {"conflict": 409, "unavailable": 503}
TEXT = {"conflict": "Команда недопустима в текущем состоянии",
        "unavailable": "Робот временно не принимает команды"}


class Guard:

    def __init__(self):
        self.lock = threading.Lock()
        self.stops = 0
        self.closed = False

    def close(self) -> None:
        with self.lock:
            self.closed = True


def fresh_state(robot: Robot, max_age: float = MAX_AGE_S) -> dict:
    snap = robot.snapshot()
    if snap is None or time.monotonic() - snap["sampled_at"] >= max_age:
        raise HTTPError(503, "Нет свежих данных робота")
    return snap["state"]


def _accepted(decision) -> JSONResponse:
    if decision == "accepted":
        return JSONResponse({"accepted": True}, status=202)
    raise HTTPError(STATUS.get(decision, 503), TEXT.get(decision, TEXT["unavailable"]))


def _empty_body(request) -> None:
    if request.json != {}:
        raise HTTPError(422, "Тело запроса должно быть {}")


def register_robot(app, robot: Robot, store, cameras) -> Guard:
    guard = Guard()

    @app.get("/api/state")
    async def state(request):
        return JSONResponse(fresh_state(robot))

    @app.get("/api/joints")
    async def joints(request):
        return JSONResponse(fresh_state(robot)["joints"])

    @app.get("/api/joints/{id:int}")
    async def joint(request, id: int):
        if not 1 <= id <= 6:
            raise HTTPError(404, "Сустав не найден")
        return JSONResponse(fresh_state(robot)["joints"][id - 1])

    @app.get("/api/telemetry")
    async def telemetry(request):
        return StreamingResponse(events(robot), "text/event-stream")

    def camera_route(name):
        async def camera(request):
            return StreamingResponse(cameras.stream(name),
                                     "multipart/x-mixed-replace; boundary=frame")
        return camera

    for name in ("overhead", "wrist"):
        app.get(f"/api/cameras/{name}")(camera_route(name))

    def control_route(action):
        async def handler(request):
            return await control(request, action, robot=robot, guard=guard)
        return handler

    for action in ACTIONS:
        app.post(f"/api/control/{action}")(control_route(action))

    @app.post("/api/scenarios/{id:int}/run")
    def run(request, id: int):
        return run_scenario(request, id, robot=robot, store=store, guard=guard)

    return guard


async def control(request, action, *, robot: Robot, guard):
    _empty_body(request)
    if action == "stop":
        # Без SQLite, свежести и ожидания места: отдельный приоритетный сигнал.
        with guard.lock:
            guard.stops += 1
            decision = robot.submit("stop")
        return _accepted(decision)
    if action not in ("start", "pause"):
        raise HTTPError(404, "Неизвестная команда")
    fresh_state(robot)
    with guard.lock:
        if guard.closed:
            raise HTTPError(503, "Сервер завершает работу")
        decision = robot.submit(action)
    return _accepted(decision)


def run_scenario(request, id: int, *, robot: Robot, store, guard):
    _empty_body(request)
    with guard.lock:
        if guard.closed:
            raise HTTPError(503, "Сервер завершает работу")
        generation = guard.stops
    if fresh_state(robot)["fsm"] != "IDLE":
        raise HTTPError(409, "Запуск сценария возможен только из IDLE")
    try:
        plan = checked_plan(store.resolve(id))   # чтение SQLite без блокировки guard
    except LookupError:
        raise HTTPError(404, "Сценарий не найден") from None
    except ConflictError:
        raise HTTPError(409, "Сценарий нельзя запустить") from None
    except UnavailableError:
        raise HTTPError(503, "Хранилище временно недоступно") from None
    except ValueError:
        raise HTTPError(422, "Сценарий содержит некорректные позы") from None
    with guard.lock:
        if guard.closed:
            raise HTTPError(503, "Сервер завершает работу")
        if guard.stops != generation:
            raise HTTPError(409, "Остановка во время подготовки запуска")
        decision = robot.submit("run", plan)
    return _accepted(decision)
