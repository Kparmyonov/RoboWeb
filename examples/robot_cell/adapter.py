from __future__ import annotations

import asyncio
import logging
import threading
import time
from collections.abc import Callable

from .contracts import Command, EpisodeResult, Plan
from .robot_base import QUEUE_SIZE, QueuedRobot

log = logging.getLogger(__name__)

JOINTS = ("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper")
KEYS = tuple(f"{j}.pos" for j in JOINTS)
CAMERA_KEYS = {"up": "overhead", "wrist": "wrist"}

SLOW_DEG_S = 15.0        
SLOW_GRIPPER_S = 30.0 
MAX_DEG_S = 45.0
HOLD_S = 0.3
ARRIVE_TOLERANCE = 6.0
ARRIVE_TIMEOUT_S = 2.0
MAX_READ_FAILURES = 5
BRAKE_TICKS = 15
CAMERA_EVERY = 2


STS3215_MAX_RES = 4095


class GripperScale:
    def __init__(self, range_min: int, range_max: int, drive_mode: int = 0):
        if range_max <= range_min:
            raise ValueError(f"Калибровка захвата: range_max {range_max} <= range_min {range_min}")
        self.span = (range_max - range_min) * 360 / STS3215_MAX_RES
        self.sign = -1.0 if drive_mode else 1.0

    @classmethod
    def from_calibration(cls, calib) -> GripperScale:
        return cls(calib.range_min, calib.range_max, getattr(calib, "drive_mode", 0))

    def to_deg(self, pct: float) -> float:
        return self.sign * (pct / 100 - 0.5) * self.span

    def to_pct(self, deg: float) -> float:
        return (self.sign * deg / self.span + 0.5) * 100


def jpeg_encoder(quality: int = 80) -> Callable[[object], bytes]:
    import cv2

    params = [cv2.IMWRITE_JPEG_QUALITY, quality]

    def encode(frame) -> bytes:
        ok, buf = cv2.imencode(".jpg", cv2.cvtColor(frame, cv2.COLOR_RGB2BGR), params)
        if not ok:
            raise ValueError("cv2.imencode не смог закодировать кадр")
        return buf.tobytes()

    return encode


class RobotAdapter(QueuedRobot):
    # Старт без сценария на реальном стенде не двигает робота: только продолжение из PAUSED.
    START_FROM_IDLE = False

    def __init__(self, publish: Callable[[EpisodeResult], None], *, cameras=None,
                 config_path=None, speed: float = SLOW_DEG_S,
                 gripper_speed: float = SLOW_GRIPPER_S, queue_size: int = QUEUE_SIZE,
                 cell_factory=None):
        super().__init__(publish, queue_size)
        self._hub = cameras
        self._config_path = config_path
        self._speed = speed
        self._gripper_speed = gripper_speed
        self._cell_factory = cell_factory      # для тестов: вернуть подставной Cell
        self._thread: threading.Thread | None = None
        # Ниже меняет только поток управления.
        self._fault: str | None = None
        self._plan: list[dict[str, float]] = []
        self._index = 0
        self._move = None
        self._arrived_at: float | None = None
        self._move_done_at: float | None = None
        self._hold_cmd: dict[str, float] | None = None
        self._last_flags = False
        self._tick = 0
        self._sent: dict[str, float] | None = None
        self.cfg = None



    async def run(self) -> None:
        loop = asyncio.get_running_loop()
        finished = loop.create_future()

        def resolve(error: Exception | None) -> None:
            if finished.done():
                return
            if error is None:
                finished.set_result(None)
            else:
                finished.set_exception(error)

        def target() -> None:
            error = None
            try:
                self._thread_main()
            except Exception as e:
                log.exception("Поток управления завершился с ошибкой")
                error = e
            try:
                loop.call_soon_threadsafe(resolve, error)
            except RuntimeError:
                pass

        self._thread = threading.Thread(target=target, name="robot-control")
        self._thread.start()
        try:
            await finished
        except asyncio.CancelledError:
            self._closing.set()
            raise

    def _thread_main(self) -> None:
        cell = self._open()
        try:
            self._control_loop(cell)
        finally:
            self._release(cell)

    def _open(self):
        if self._cell_factory is not None:
            cell = self._cell_factory()
            self.cfg = cell.cfg
        else:
            from so101_cell.config import load_config
            from so101_cell.hardware import Cell

            self.cfg = load_config(self._config_path)
            cell = Cell(self.cfg, follower=True, leader=False,
                        cameras=[k for k in CAMERA_KEYS if k in self.cfg.cameras])
            cell.connect()
        self._configure(self.cfg)
        calib = getattr(cell.robot, "calibration", None) or {}
        if "gripper" not in calib:
            raise RuntimeError("Нет калибровки захвата follower: не перевести 0..100 в градусы")
        self._gripper = GripperScale.from_calibration(calib["gripper"])
        self._hold_cmd = cell.clamp.output     # удерживать позицию, где робот стоит
        return cell

    def _configure(self, cfg) -> None:
        self._fps = cfg.fps
        self._period = 1.0 / cfg.fps
        fsm = getattr(cfg, "fsm", None)
        cap = fsm.move_speed if fsm is not None else MAX_DEG_S
        if self._speed > cap:
            log.warning("Скорость %.1f °/с выше fsm.move_speed, снижена до %.1f", self._speed, cap)
            self._speed = cap
        self._tolerance = fsm.arrive_tolerance if fsm is not None else ARRIVE_TOLERANCE
        self._arrive_timeout = fsm.arrive_timeout_s if fsm is not None else ARRIVE_TIMEOUT_S
        from so101_cell.motion import MoveTo, body_error, joint_speeds

        self._MoveTo, self._body_error = MoveTo, body_error
        self._speeds = joint_speeds(self._speed, self._gripper_speed)

    def _control_loop(self, cell) -> None:
        if self._cell_factory is None:
            from so101_cell.loop import Ticker
            ticker = Ticker(self._fps)
            wait = ticker.wait
        else:
            def wait():
                time.sleep(self._period)
        failures = 0
        report = None
        while not self._closing.is_set():
            now = time.monotonic()
            try:
                obs = cell.get_observation()
                failures = 0
            except Exception as e:             # обрыв serial или камеры
                failures += 1
                self._set_fault(f"Нет данных от робота: {type(e).__name__}")
                log.error("Чтение наблюдения не удалось (%d подряд): %s", failures, e)
                if failures >= MAX_READ_FAILURES:
                    raise
                obs = None
            command = self.on_cycle(obs, cell.clamp.output, report, now)
            cell.send(command)
            report = cell.last_report
            if obs is not None:
                self._publish_frames(obs)
            wait()

    def _release(self, cell) -> None:
        try:
            hold = cell.clamp.output
            for _ in range(BRAKE_TICKS):
                cell.send(hold)
                time.sleep(getattr(self, "_period", 1 / 30))
        except Exception:
            log.exception("Не удалось удержать позицию перед отключением")
        finally:
            log.warning("Отключение follower: момент снят, рука обмякнет")
            cell.disconnect()

    def on_cycle(self, obs, sent, report, now: float) -> dict[str, float] | None:
        dt = self._tick_timing(now) or 0.0
        self._tick += 1
        self._sent = sent
        stop, commands = self._take_commands()

        self._watch_report(report)
        if stop:
            self._on_stop(sent)
        if obs is not None and self._fault is None:
            for command, poses in commands:
                if self._check(command):
                    self._execute(command, poses, sent)
        elif commands:
            self.rejected += len(commands)

        if self._fsm == "RUNNING" and obs is not None:
            self._running_s += dt
            command = self._advance(obs, sent, now)
        else:
            command = self._hold_cmd
        if obs is not None:
            self._measure(obs, now)
        return command

    def _watch_report(self, report) -> None:
        if report is None or self._fsm != "RUNNING":
            self._last_flags = False
            return
        flagged = bool(report.rejected or report.watchdog_tripped
                       or "position" in report.limited.values())
        if flagged and not self._last_flags:
            self._safety_events += 1
            log.warning("Защита ограничила команду: %s", report)
        self._last_flags = flagged

    def _on_stop(self, sent) -> None:
        self._hold_cmd = dict(sent)
        if self._fsm in ("RUNNING", "PAUSED"):
            self._finish(success=False)
        self._fsm, self._fault, self._safety = "IDLE", None, "OK"
        self._move = None

    def _execute(self, command: Command, poses: Plan | None, sent) -> None:
        if command == "pause":
            self._fsm, self._hold_cmd, self._move = "PAUSED", dict(sent), None
            return
        if command == "start":
            self._fsm = "RUNNING"
            return
        targets = [self._to_action(pose) for pose in poses]
        outside = self._outside_limits(targets)
        if outside:
            self.rejected += 1
            log.warning("Сценарий отклонён: %s", outside)
            return
        self._plan, self._index, self._move = targets, 0, None
        self._running_s, self._safety_events = 0.0, 0
        self._fsm = "RUNNING"

    def _to_action(self, pose) -> dict[str, float]:
        action = dict(zip(KEYS, pose))
        action["gripper.pos"] = self._gripper.to_pct(pose[5])
        return action

    def _outside_limits(self, targets) -> str | None:
        limits = self.cfg.safety.limits
        for n, target in enumerate(targets, 1):
            for j in JOINTS:
                lo, hi = limits[j]
                v = target[f"{j}.pos"]
                if not lo <= v <= hi:
                    if j == "gripper":
                        g = self._gripper
                        lo, hi = sorted((g.to_deg(lo), g.to_deg(hi)))
                        v = g.to_deg(v)
                    return f"поза {n}: {j}={v:.1f}° вне [{lo:.1f}, {hi:.1f}]"
        return None

    def _advance(self, obs, sent, now: float) -> dict[str, float]:
        target = self._plan[self._index]
        if self._move is None:
            self._move = self._MoveTo(dict(sent), target, self._speeds, self._fps)
            self._move_done_at = self._arrived_at = None
        command = self._move.next()
        if not self._move.done:
            return command
        if self._move_done_at is None:
            self._move_done_at = now
        key, err = self._body_error({k: float(obs[k]) for k in KEYS}, target)
        if err > self._tolerance:
            if now - self._move_done_at > self._arrive_timeout:
                self._set_fault(f"Поза {self._index + 1}: {key} не дошёл на {err:.1f}°")
            return command
        if self._arrived_at is None:
            self._arrived_at = now
        if now - self._arrived_at >= HOLD_S:
            self._index += 1
            self._move = None
            if self._index >= len(self._plan):
                self._hold_cmd = dict(target)
                self._finish(success=True)
        return command

    def _set_fault(self, reason: str) -> None:
        if self._fault is None:
            log.error("FAULT: %s", reason)
        self._fault = reason
        was_moving = self._fsm in ("RUNNING", "PAUSED")
        self._fsm, self._safety, self._move = "FAULT", "BLOCKED", None
        if self._sent is not None:
            self._hold_cmd = dict(self._sent)
        if was_moving:
            self._safety_events += 1
            self._finish(success=False)

    def _finish(self, success: bool) -> None:
        if self._fsm != "FAULT":
            self._fsm = "IDLE"
        self._plan, self._index, self._move = [], 0, None
        self._publish_episode(success)

    def _measure(self, obs, now: float) -> None:
        state = {
            "fsm": self._fsm, "safety": self._safety, "hz": round(self._hz) or self._fps,
            "joints": [{"deg": round(self._deg(k, obs[k]), 2), "ma": None, "c": None}
                       for k in KEYS],
        }
        if self._fsm == "RUNNING" or self._fsm == "PAUSED":
            state["phase"] = f"поза {self._index + 1}/{len(self._plan)}"
        elif self._fault:
            state["phase"] = self._fault
        self._set_snapshot(state, now)

    def _deg(self, key: str, value) -> float:
        value = float(value)
        return self._gripper.to_deg(value) if key == "gripper.pos" else value

    def _publish_frames(self, obs) -> None:
        if self._hub is None or self._tick % CAMERA_EVERY:
            return
        for key, name in CAMERA_KEYS.items():
            frame = obs.get(key)
            if frame is not None:
                try:
                    self._hub.publish(name, frame)
                except Exception:
                    log.exception("Кадр %s не передан", name)
