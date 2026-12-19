"""RoboWeb · участник 3. RobotAdapter на подставном Cell с настоящими SafetyClamp и MoveTo."""
from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("so101_cell", reason="so101_cell не установлен: тесты реального стенда пропущены")

from so101_cell.config import SafetyConfig
from so101_cell.safety import ClampReport, SafetyClamp

from examples.robot_cell.adapter import JOINTS, KEYS, GripperScale, RobotAdapter

LIMITS = {j: (-90.0, 90.0) for j in JOINTS[:5]} | {"gripper": (0.0, 100.0)}
START = {k: 0.0 for k in KEYS} | {"gripper.pos": 20.0}
GRIP = SimpleNamespace(range_min=1400, range_max=3000, drive_mode=0)
SCALE = GripperScale.from_calibration(GRIP)
# Позы api.md: шесть углов, захват тоже в градусах.
A = (10.0, -10.0, 15.0, 0.0, 0.0, SCALE.to_deg(50.0))
B = (0.0, 0.0, 0.0, 0.0, 0.0, SCALE.to_deg(20.0))


def action(pose):
    return dict(zip(KEYS, pose[:5])) | {"gripper.pos": SCALE.to_pct(pose[5])}


class FakeCell:

    def __init__(self, lag=False):
        self.cfg = SimpleNamespace(fps=30, fsm=None, safety=SafetyConfig(
            limits=LIMITS, max_velocity={j: 8.0 for j in JOINTS},
            max_accel={j: 6.0 for j in JOINTS}, watchdog_ticks=5))
        self.robot = SimpleNamespace(calibration={"gripper": GRIP})
        self.clamp = SafetyClamp(self.cfg.safety)
        self.clamp.reset(START)
        self.last_report = ClampReport()
        self.lag = lag
        self.sent = []
        self.fail_reads = 0
        self.disconnected = False

    def get_observation(self):
        if self.fail_reads:
            self.fail_reads -= 1
            raise OSError("serial")
        pos = START if self.lag else self.clamp.output
        return dict(pos) | {"gripper.load": 0.0, "up": "frame-up", "wrist": "frame-wrist"}

    def send(self, action):
        out, self.last_report = self.clamp.step(action)
        self.sent.append(out)
        return out

    def disconnect(self):
        self.disconnected = True


def adapter_with(cell, episodes=None, **kw):
    robot = RobotAdapter((episodes if episodes is not None else []).append,
                         cell_factory=lambda: cell, **kw)
    robot._open()
    return robot


CLOCK = [1000.0]


def tick(robot, cell, n=1, t0=CLOCK):
    for _ in range(n):
        t0[0] += 1 / 30
        try:
            obs = cell.get_observation()
        except OSError:
            obs = None
        cmd = robot.on_cycle(obs, cell.clamp.output, cell.last_report, t0[0])
        cell.send(cmd)


def fsm(robot):
    return robot.snapshot()["state"]["fsm"]


def until_idle(robot, cell, limit=3000):
    for _ in range(limit):
        tick(robot, cell)
        if fsm(robot) != "RUNNING":
            return
    raise AssertionError("сценарий не завершился")


def test_runs_plan_through_clamp_and_publishes_success():
    episodes, cell = [], FakeCell()
    robot = adapter_with(cell, episodes, speed=30.0)
    tick(robot, cell)
    state = robot.snapshot()["state"]
    assert state["fsm"] == "IDLE"
    assert state["joints"][5] == {"deg": round(SCALE.to_deg(20.0), 2), "ma": None, "c": None}
    assert robot.submit("run", (A, B)) == "accepted"
    tick(robot, cell)
    assert fsm(robot) == "RUNNING" and robot.snapshot()["state"]["phase"] == "поза 1/2"
    until_idle(robot, cell)
    assert episodes[-1]["success"] is True and episodes[-1]["safety_events"] == 0
    assert cell.clamp.output == pytest.approx(action(B))
    steps = [abs(b[k] - a[k]) for a, b in zip(cell.sent, cell.sent[1:]) for k in KEYS[:5]]
    assert max(steps) <= 30.0 * 1.6 / 30     # пик косинуса ≈ π/2 средней скорости


def test_start_from_idle_is_conflict_and_pause_resume():
    cell = FakeCell()
    robot = adapter_with(cell)
    tick(robot, cell)
    assert robot.submit("start") == "conflict"          # без сценария робот не едет
    robot.submit("run", (A,))
    tick(robot, cell, 5)
    assert robot.submit("pause") == "accepted"
    tick(robot, cell)
    paused_at = dict(cell.clamp.output)
    tick(robot, cell, 20)
    assert fsm(robot) == "PAUSED"
    assert cell.clamp.output == pytest.approx(paused_at, abs=1.0)   # стоит на месте
    assert robot.submit("start") == "accepted"
    until_idle(robot, cell)
    assert cell.clamp.output == pytest.approx(action(A))


def test_pose_outside_limits_rejected_without_motion():
    cell = FakeCell()
    robot = adapter_with(cell)
    tick(robot, cell)
    assert robot.submit("run", ((120.0, 0, 0, 0, 0, 0),)) == "accepted"
    tick(robot, cell, 3)
    assert fsm(robot) == "IDLE" and robot.rejected == 1
    assert cell.clamp.output == pytest.approx(START)


def test_stop_mid_run_holds_and_logs_failure():
    episodes, cell = [], FakeCell()
    robot = adapter_with(cell, episodes)
    tick(robot, cell)
    robot.submit("run", (A,))
    tick(robot, cell, 10)
    assert robot.submit("stop") == "accepted"
    tick(robot, cell)
    assert fsm(robot) == "IDLE" and episodes[-1]["success"] is False
    tick(robot, cell, 5)
    here = dict(cell.clamp.output)
    tick(robot, cell, 30)
    assert cell.clamp.output == pytest.approx(here, abs=0.01)


def test_arm_that_does_not_arrive_faults_until_stop():
    episodes, cell = [], FakeCell(lag=True)
    robot = adapter_with(cell, episodes)
    tick(robot, cell)
    robot.submit("run", (A,))
    for _ in range(600):
        tick(robot, cell)
        if fsm(robot) == "FAULT":
            break
    state = robot.snapshot()["state"]
    assert state["fsm"] == "FAULT" and state["safety"] == "BLOCKED" and "не дошёл" in state["phase"]
    assert episodes[-1]["success"] is False
    assert robot.submit("run", (B,)) == "conflict"
    robot.submit("stop")
    tick(robot, cell)
    assert robot.snapshot()["state"]["safety"] == "OK" and fsm(robot) == "IDLE"


def test_read_failure_faults_and_stops_publishing():
    cell = FakeCell()
    robot = adapter_with(cell)
    tick(robot, cell)
    sampled = robot.snapshot()["sampled_at"]
    cell.fail_reads = 1
    robot._set_fault("Нет данных от робота: OSError")
    tick(robot, cell)
    assert robot.snapshot()["sampled_at"] == sampled   # старый снимок не обновлялся
    tick(robot, cell)
    assert fsm(robot) == "FAULT"


def test_thread_loop_closes_and_disconnects_after_braking():
    cell = FakeCell()
    robot = RobotAdapter(lambda r: None, cell_factory=lambda: cell)

    async def scenario():
        task = asyncio.create_task(robot.run())
        for _ in range(100):
            await asyncio.sleep(0.02)
            if robot.snapshot():
                break
        assert fsm(robot) == "IDLE"
        assert robot._thread.name == "robot-control" and not robot._thread.daemon
        await robot.close()
        await asyncio.wait_for(task, 3)

    asyncio.run(scenario())
    assert cell.disconnected and len(cell.sent) >= 15
    assert not robot._thread.is_alive()
    assert robot.submit("start") == "unavailable"


def test_thread_error_reaches_run_and_disconnects():
    cell = FakeCell()
    cell.fail_reads = 10
    robot = RobotAdapter(lambda r: None, cell_factory=lambda: cell)
    with pytest.raises(OSError):
        asyncio.run(robot.run())
    robot._thread.join(2)
    assert cell.disconnected


def test_cancelled_run_still_brakes_and_disconnects():
    cell = FakeCell()
    robot = RobotAdapter(lambda r: None, cell_factory=lambda: cell)

    async def scenario():
        task = asyncio.create_task(robot.run())
        await asyncio.sleep(0.2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())
    robot._thread.join(3)
    assert cell.disconnected and not robot._thread.is_alive()


def test_repeated_read_failures_end_loop_and_disconnect():
    cell = FakeCell()
    cell.fail_reads = 10
    robot = RobotAdapter(lambda r: None, cell_factory=lambda: cell)
    with pytest.raises(OSError):
        robot._thread_main()
    assert cell.disconnected


def test_frames_go_to_hub_every_second_tick():
    published = []
    hub = SimpleNamespace(publish=lambda name, frame: published.append((name, frame)))
    cell = FakeCell()
    robot = adapter_with(cell, cameras=hub)
    for _ in range(4):
        robot._tick += 1
        robot._publish_frames(cell.get_observation())
    assert published == [("overhead", "frame-up"), ("wrist", "frame-wrist")] * 2


def test_speed_capped_by_cell_config():
    cell = FakeCell()
    cell.cfg.fsm = SimpleNamespace(move_speed=20.0, arrive_tolerance=3.0, arrive_timeout_s=1.0)
    robot = adapter_with(cell, speed=100.0)
    assert robot._speed == 20.0 and robot._tolerance == 3.0


def test_gripper_degrees_match_lerobot_normalization():
    lo, hi = GRIP.range_min, GRIP.range_max
    for raw in (lo, 1800, 2200, hi):
        pct = (raw - lo) / (hi - lo) * 100
        deg = (raw - (lo + hi) / 2) * 360 / 4095
        assert SCALE.to_deg(pct) == pytest.approx(deg)
        assert SCALE.to_pct(deg) == pytest.approx(pct)
    flipped = GripperScale(lo, hi, drive_mode=1)
    assert flipped.to_deg(100 - 25.0) == pytest.approx(SCALE.to_deg(25.0))
    with pytest.raises(ValueError):
        GripperScale(3000, 1400)


def test_gripper_pose_outside_range_rejected():
    cell = FakeCell()
    robot = adapter_with(cell)
    tick(robot, cell)
    robot.submit("run", ((0, 0, 0, 0, 0, SCALE.span),))   # дальше конца хода
    tick(robot, cell, 2)
    assert fsm(robot) == "IDLE" and robot.rejected == 1


def test_missing_gripper_calibration_fails_loudly():
    cell = FakeCell()
    cell.robot.calibration = {}
    with pytest.raises(RuntimeError, match="калибровки захвата"):
        adapter_with(cell)
