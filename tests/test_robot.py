"""RoboWeb · участник 3. Тесты без сервера: заглушки ядра подменяются простыми классами."""
from __future__ import annotations

import asyncio
import math
import queue
import threading
import time

import pytest

from examples.robot_cell import robot_api
from examples.robot_cell.app import MOCK_FRAMES
from examples.robot_cell.cameras import CameraHub
from examples.robot_cell.contracts import ConflictError, UnavailableError
from examples.robot_cell.events import EpisodeQueue, consume_episodes, publish_episode
from examples.robot_cell.mock_robot import HOME, MockRobot
from examples.robot_cell.plan import checked_plan
from examples.robot_cell.telemetry import events

A = (10.0, -20.0, 30.0, 0.0, 5.0, 30.0)
B = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)


class FakeHTTPError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


class FakeJSON:
    def __init__(self, data, status=200):
        self.data, self.status = data, status


class FakeStream:
    def __init__(self, chunks, content_type):
        self.chunks, self.content_type = chunks, content_type


class FakeRequest:
    def __init__(self, json=None):
        self.json = {} if json is None else json


class FakeApp:
    def __init__(self):
        self.routes = {}

    def _add(self, method, path):
        def deco(handler):
            self.routes[(method, path)] = handler
            return handler
        return deco

    def get(self, path):
        return self._add("GET", path)

    def post(self, path):
        return self._add("POST", path)


@pytest.fixture(autouse=True)
def fake_core(monkeypatch):
    monkeypatch.setattr(robot_api, "HTTPError", FakeHTTPError)
    monkeypatch.setattr(robot_api, "JSONResponse", FakeJSON)
    monkeypatch.setattr(robot_api, "StreamingResponse", FakeStream)


def ticking(robot, n=1, start=None):
    t = time.monotonic() if start is None else start
    for i in range(n):
        robot.step(t + i / 30)
    return t + n / 30


def run_until_idle(robot, limit=3000):
    t = time.monotonic()
    for i in range(limit):
        robot.step(t + i / 30)
        if robot.snapshot()["state"]["fsm"] == "IDLE":
            return
    raise AssertionError("цикл не завершился")


# --- MockRobot ---

def test_snapshot_none_until_first_measurement_and_independent_copy():
    robot = MockRobot(lambda r: None)
    assert robot.snapshot() is None
    assert robot.submit("start") == "unavailable"
    ticking(robot)
    snap = robot.snapshot()
    assert snap["state"]["fsm"] == "IDLE" and len(snap["state"]["joints"]) == 6
    snap["state"]["joints"][0]["deg"] = 999
    assert robot.snapshot()["state"]["joints"][0]["deg"] != 999


def test_run_plan_reaches_poses_and_publishes_success():
    episodes = []
    robot = MockRobot(episodes.append)
    ticking(robot)
    assert robot.submit("run", (A, B, A)) == "accepted"
    ticking(robot)
    assert robot.snapshot()["state"]["fsm"] == "RUNNING"
    run_until_idle(robot)
    assert [j["deg"] for j in robot.snapshot()["state"]["joints"]] == pytest.approx(A, abs=0.1)
    (result,) = episodes
    assert result["success"] is True and result["duration"] > 0 and result["at"].endswith("Z")
    assert set(result) == {"at", "success", "duration", "safety_events"}


def test_motion_is_rate_limited():
    robot = MockRobot(lambda r: None)
    ticking(robot)
    robot.submit("run", ((90.0, 0, 0, 0, 0, 0),))
    before = robot.snapshot()["state"]["joints"][0]["deg"]
    ticking(robot)
    after = robot.snapshot()["state"]["joints"][0]["deg"]
    assert 0 < after - before <= 2.0


def test_transitions_pause_resume_and_conflicts():
    robot = MockRobot(lambda r: None)
    ticking(robot)
    assert robot.submit("pause") == "conflict"
    assert robot.submit("run", ()) == "conflict"
    assert robot.submit("run", ((math.nan,) * 6,)) == "conflict"
    assert robot.submit("start") == "accepted"
    ticking(robot)
    assert robot.submit("run", (A,)) == "conflict"
    assert robot.submit("pause") == "accepted"
    ticking(robot)
    assert robot.snapshot()["state"]["fsm"] == "PAUSED"
    assert robot.submit("start") == "accepted"
    ticking(robot)
    assert robot.snapshot()["state"]["fsm"] == "RUNNING"


def test_stop_with_full_queue_cancels_pending_runs():
    episodes = []
    robot = MockRobot(episodes.append, queue_size=2)
    ticking(robot)
    assert robot.submit("start") == "accepted"
    ticking(robot)
    assert robot.submit("pause") == "accepted"
    assert robot.submit("pause") == "accepted"
    assert robot.submit("pause") == "unavailable"
    assert robot.submit("stop") == "accepted"
    ticking(robot)
    assert robot.snapshot()["state"]["fsm"] == "IDLE"
    assert episodes[-1]["success"] is False
    assert robot.rejected == 0


def test_controller_rechecks_at_execution():
    robot = MockRobot(lambda r: None)
    ticking(robot)
    assert robot.submit("start") == "accepted"
    robot.set_safety(False)
    ticking(robot)
    state = robot.snapshot()["state"]
    assert state["fsm"] == "IDLE" and state["safety"] == "BLOCKED"
    assert robot.rejected == 1
    assert robot.submit("start") == "conflict"


def test_out_of_limits_plan_rejected_by_controller():
    robot = MockRobot(lambda r: None)
    ticking(robot)
    assert robot.submit("run", ((500.0, 0, 0, 0, 0, 0),)) == "accepted"
    ticking(robot)
    assert robot.snapshot()["state"]["fsm"] == "IDLE" and robot.rejected == 1


async def test_run_and_close():
    robot = MockRobot(lambda r: None)
    task = asyncio.create_task(robot.run())
    await asyncio.sleep(0.2)
    assert robot.snapshot()["state"]["fsm"] == "IDLE"
    await robot.close()
    await robot.close()
    await asyncio.wait_for(task, 1)
    assert robot.submit("start") == "unavailable"
    assert robot.submit("stop") == "accepted"


# --- HTTP-обработчики ---

def routes_for(robot, store=None):
    app = FakeApp()
    guard = robot_api.register_robot(app, robot, store, CameraHub())
    return app.routes, guard


async def test_control_routes_bind_their_own_action():
    seen = []

    class Recorder(MockRobot):
        def submit(self, command, poses=None):
            seen.append(command)
            return "accepted"

    robot = Recorder(lambda r: None)
    ticking(robot)
    routes, _ = routes_for(robot)
    for action in ("start", "pause", "stop"):
        resp = await routes[("POST", f"/api/control/{action}")](FakeRequest())
        assert (resp.status, resp.data) == (202, {"accepted": True})
    assert seen == ["start", "pause", "stop"]


async def test_stale_snapshot_gives_503_but_stop_still_works():
    robot = MockRobot(lambda r: None)
    routes, _ = routes_for(robot)
    with pytest.raises(FakeHTTPError) as e:                 # ещё нет измерений
        await routes[("GET", "/api/state")](FakeRequest())
    assert e.value.status == 503
    ticking(robot, start=time.monotonic() - 3)               # снимок трёхсекундной давности
    for path in ("/api/state", "/api/joints"):
        with pytest.raises(FakeHTTPError) as e:
            await routes[("GET", path)](FakeRequest())
        assert e.value.status == 503
    with pytest.raises(FakeHTTPError) as e:
        await routes[("POST", "/api/control/start")](FakeRequest())
    assert e.value.status == 503
    resp = await routes[("POST", "/api/control/stop")](FakeRequest())
    assert resp.status == 202


async def test_joint_by_id_and_conflict_and_body():
    robot = MockRobot(lambda r: None)
    ticking(robot)
    routes, _ = routes_for(robot)
    joint = await routes[("GET", "/api/joints/{id:int}")](FakeRequest(), id=6)
    assert joint.data["deg"] == HOME[5]
    with pytest.raises(FakeHTTPError) as e:
        await routes[("GET", "/api/joints/{id:int}")](FakeRequest(), id=7)
    assert e.value.status == 404
    with pytest.raises(FakeHTTPError) as e:
        await routes[("POST", "/api/control/pause")](FakeRequest())
    assert e.value.status == 409
    with pytest.raises(FakeHTTPError) as e:
        await routes[("POST", "/api/control/start")](FakeRequest({"x": 1}))
    assert e.value.status == 422


class FakeStore:
    def __init__(self, plan=(A, B, A), error=None, during=None):
        self.plan, self.error, self.during = plan, error, during

    def resolve(self, id):
        if self.during:
            self.during()
        if self.error:
            raise self.error
        return self.plan


def test_run_scenario_accepts_and_passes_plan():
    robot = MockRobot(lambda r: None)
    ticking(robot)
    routes, _ = routes_for(robot, FakeStore(plan=[list(A), list(B)]))
    resp = routes[("POST", "/api/scenarios/{id:int}/run")](FakeRequest(), id=1)
    assert resp.status == 202
    ticking(robot)
    assert robot.snapshot()["state"]["fsm"] == "RUNNING"


@pytest.mark.parametrize("error,status", [
    (LookupError("нет"), 404), (ValueError("плохо"), 422),
    (ConflictError("занято"), 409), (UnavailableError("нет"), 503),
])
def test_run_scenario_maps_store_errors(error, status):
    robot = MockRobot(lambda r: None)
    ticking(robot)
    routes, _ = routes_for(robot, FakeStore(error=error))
    with pytest.raises(FakeHTTPError) as e:
        routes[("POST", "/api/scenarios/{id:int}/run")](FakeRequest(), id=1)
    assert e.value.status == status


def test_run_scenario_rejected_when_stop_arrives_during_resolve():
    robot = MockRobot(lambda r: None)
    ticking(robot)
    app = FakeApp()
    store = FakeStore(during=lambda: asyncio.run(
        app.routes[("POST", "/api/control/stop")](FakeRequest())))
    robot_api.register_robot(app, robot, store, CameraHub())
    with pytest.raises(FakeHTTPError) as e:
        app.routes[("POST", "/api/scenarios/{id:int}/run")](FakeRequest(), id=1)
    assert e.value.status == 409
    ticking(robot)
    assert robot.snapshot()["state"]["fsm"] == "IDLE"


async def test_closed_guard_blocks_new_commands():
    robot = MockRobot(lambda r: None)
    ticking(robot)
    routes, guard = routes_for(robot, FakeStore())
    guard.close()
    with pytest.raises(FakeHTTPError) as e:
        await routes[("POST", "/api/control/start")](FakeRequest())
    assert e.value.status == 503
    with pytest.raises(FakeHTTPError) as e:
        routes[("POST", "/api/scenarios/{id:int}/run")](FakeRequest(), id=1)
    assert e.value.status == 503


# --- события, SSE, камеры ---

def test_publish_episode_counts_drops_and_consumer_drains():
    q = EpisodeQueue(maxsize=2)
    for i in range(3):
        publish_episode(q, {"at": "x", "success": True, "duration": i, "safety_events": 0})
    assert q.dropped == 1

    class Store:
        def __init__(self):
            self.rows = []

        def record(self, e):
            if e["duration"] == 0:
                raise RuntimeError("диск")             # ошибка записи не останавливает поток
            self.rows.append(e)

    store, stop = Store(), threading.Event()
    stop.set()                                         # сразу на выход: должен дописать очередь
    consume_episodes(q, store, stop, poll_s=0.01)
    assert [e["duration"] for e in store.rows] == [1]
    assert q.empty()


def test_publish_episode_never_blocks_on_plain_queue():
    q = queue.Queue(maxsize=1)
    publish_episode(q, {})
    publish_episode(q, {})                             # без счётчика: просто не блокируется
    assert q.qsize() == 1


async def test_telemetry_sends_fresh_snapshots_once():
    robot = MockRobot(lambda r: None)
    stream = events(robot, interval=0.01, keepalive=10)
    ticking(robot)
    first = await asyncio.wait_for(anext(stream), 1)
    assert first.startswith(b"data: {") and first.endswith(b"\n\n") and b"\n" not in first[:-2]
    nxt = asyncio.ensure_future(anext(stream))
    await asyncio.sleep(0.05)
    assert not nxt.done()                              # тот же снимок не повторяется
    ticking(robot)
    assert (await asyncio.wait_for(nxt, 1)).startswith(b"data: ")
    await stream.aclose()


async def test_telemetry_skips_stale_snapshot():
    robot = MockRobot(lambda r: None)
    ticking(robot, start=time.monotonic() - 5)
    stream = events(robot, interval=0.01, keepalive=0.05)
    assert await asyncio.wait_for(anext(stream), 1) == b": keepalive\n\n"
    await stream.aclose()


async def test_camera_stream_multipart_latest_frame():
    jpeg = (MOCK_FRAMES / "wrist.jpg").read_bytes()
    assert jpeg[:3] == b"\xff\xd8\xff"
    hub = CameraHub(fps=100)
    stream = hub.stream("wrist")
    hub.publish("wrist", b"old")
    hub.publish("wrist", jpeg)
    chunk = await asyncio.wait_for(anext(stream), 1)
    head = b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n" % len(jpeg)
    assert chunk == head + jpeg + b"\r\n"
    with pytest.raises(KeyError):
        hub.publish("side", b"x")
    await hub.close()
    with pytest.raises(StopAsyncIteration):
        await asyncio.wait_for(anext(stream), 1)


async def test_camera_encoder_runs_off_thread():
    threads = []

    def encoder(frame):
        threads.append(threading.current_thread().name)
        return b"jpeg:" + frame.encode()

    hub = CameraHub(encoder=encoder, fps=100)
    hub.publish("overhead", "raw")
    for _ in range(100):
        if hub.latest("overhead"):
            break
        await asyncio.sleep(0.01)
    assert hub.latest("overhead")[1] == b"jpeg:raw"
    assert threads[0].startswith("jpeg")
    await hub.close()


def test_checked_plan():
    assert checked_plan([[1, 2, 3, 4, 5, 6]]) == ((1.0, 2.0, 3.0, 4.0, 5.0, 6.0),)
    for bad in ([], [[1, 2, 3]], [[math.inf] * 6], [[True] * 6], "abc", None):
        with pytest.raises(ValueError):
            checked_plan(bad)
