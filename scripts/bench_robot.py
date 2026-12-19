"""RoboWeb · участник 3. Пошаговая проверка RobotAdapter на стенде, без HTTP.

    python scripts/bench_robot.py                   # шаги 1-2: только чтение
    python scripts/bench_robot.py --move            # + шаги 3-4: малые переезды и stop
    python scripts/bench_robot.py --move --poses poses.json   # + шаг 5: свои позы

Каждое движение сначала печатается и ждёт Enter (q — пропустить). Ctrl-C в любой момент
отправляет stop. Всё идёт через RobotAdapter, то есть через SafetyClamp so101_cell.
poses.json: [[pan, lift, elbow, wrist_flex, wrist_roll, gripper], ...] в градусах,
в тех же единицах, что /api/joints (захват тоже в градусах).

Шумит libjpeg C270 — фильтровать в shell:
    python scripts/bench_robot.py 2> >(grep --line-buffered -v "Corrupt JPEG data" >&2)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import time
from pathlib import Path

# Запуск как `python scripts/bench_robot.py` из корня: добавить корень репозитория в путь,
# чтобы импортировался пакет examples (pytest делает то же через pythonpath = ["."]).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from examples.robot_cell.adapter import JOINTS, SLOW_DEG_S, RobotAdapter, jpeg_encoder
from examples.robot_cell.cameras import CameraHub

CONNECT_TIMEOUT_S = 30.0
READ_S = 3.0
MOVE_TIMEOUT_S = 60.0


def fmt(pose) -> str:
    return "  ".join(f"{j}={v:7.2f}" for j, v in zip(JOINTS, pose))


SHORT = ("pan", "lift", "elbow", "wflex", "roll", "grip")


def status_line(state) -> str:
    """Одна строка короче ширины терминала: при переносе \r не вернёт курсор в её начало."""
    joints = " ".join(f"{n} {j['deg']:6.1f}" for n, j in zip(SHORT, state["joints"]))
    line = f"  {state['fsm']:7s} {state.get('phase', ''):9s} {joints}"
    return line[: shutil.get_terminal_size((80, 24)).columns - 1]


def prompt(text: str) -> str:
    # input(prompt) в терминале пишет подсказку в stderr, а фильтр `2> >(grep ...)`
    # держит неполную строку до перевода строки. Поэтому подсказка идёт в stdout.
    sys.stdout.write(text)
    sys.stdout.flush()
    return input()


def joints_of(robot) -> tuple[float, ...]:
    return tuple(j["deg"] for j in robot.snapshot()["state"]["joints"])


async def ask(text: str) -> bool:
    answer = await asyncio.to_thread(prompt, f"{text} [Enter = да, q = пропустить] ")
    return answer.strip().lower() not in ("q", "n", "н", "й")


async def wait_snapshot(robot, task) -> None:
    deadline = time.monotonic() + CONNECT_TIMEOUT_S
    while robot.snapshot() is None:
        if task.done():
            task.result()                      # поднимет ошибку подключения как есть
            raise RuntimeError("Цикл управления завершился без единого снимка")
        if time.monotonic() > deadline:
            raise TimeoutError(f"Нет снимка за {CONNECT_TIMEOUT_S:.0f} с после запуска")
        await asyncio.sleep(0.1)


async def wait_idle(robot, episodes, before: int) -> dict:
    deadline = time.monotonic() + MOVE_TIMEOUT_S
    while len(episodes) == before:
        state = robot.snapshot()["state"]
        print("\r\033[K" + status_line(state), end="", flush=True)
        if state["fsm"] == "FAULT" and len(episodes) == before:
            break
        if time.monotonic() > deadline:
            robot.submit("stop")
            raise TimeoutError("Переезд не закончился, отправлен stop")
        await asyncio.sleep(0.1)
    print()
    state = robot.snapshot()["state"]
    if state["fsm"] == "FAULT":
        print(f"  FAULT: {state.get('phase')}. Снимаю stop-ом.")
        robot.submit("stop")
        await asyncio.sleep(0.2)
    return episodes[-1] if len(episodes) > before else {}


async def run_plan(robot, episodes, plan, label) -> None:
    print(f"\n{label}:")
    for n, pose in enumerate(plan, 1):
        print(f"  поза {n}: {fmt(pose)}")
    if not await ask("  Выполнить?"):
        return
    before = len(episodes)
    decision = robot.submit("run", plan)
    print(f"  submit -> {decision}")
    if decision != "accepted":
        return
    result = await wait_idle(robot, episodes, before)
    error = max(abs(a - b) for a, b in zip(joints_of(robot)[:5], plan[-1][:5]))
    print(f"  итог: {result}  макс. ошибка корпуса {error:.2f}°  отклонено: {robot.rejected}")


async def bench(args, cell_factory=None) -> None:
    episodes: list[dict] = []
    hub = CameraHub(encoder=jpeg_encoder() if cell_factory is None else (lambda f: b"fake-jpeg"))
    robot = RobotAdapter(episodes.append, cameras=hub, config_path=args.cell_config,
                         speed=args.speed, cell_factory=cell_factory)

    print("Шаг 1. Подключение (follower + камеры, без leader). Рука должна стоять свободно.")
    task = asyncio.create_task(robot.run())
    try:
        await wait_snapshot(robot, task)
        state = robot.snapshot()["state"]
        print(f"  подключено: fsm={state['fsm']} safety={state['safety']}")
        print(f"  суставы: {fmt(joints_of(robot))}")

        print(f"\nШаг 2. Чтение {READ_S:.0f} с: частота, интервалы, камеры.")
        robot.max_interval = 0.0
        await asyncio.sleep(READ_S)
        state = robot.snapshot()["state"]
        print(f"  частота {state['hz']} Гц, макс. интервал {robot.max_interval * 1000:.0f} мс"
              f" (норма около 33)")
        for name in hub.names:
            frame = hub.latest(name)
            if frame is None:
                print(f"  камера {name}: кадров нет")
                continue
            out = Path(args.out) / f"roboweb_bench_{name}.jpg"
            out.write_bytes(frame[1])
            print(f"  камера {name}: {frame[0]} кадров, последний -> {out}")
        if not args.move:
            print("\nБез --move движения пропущены.")
            return

        home = joints_of(robot)
        j = JOINTS.index(args.joint)
        nudged = tuple(v + args.delta if i == j else v for i, v in enumerate(home))
        await run_plan(robot, episodes, (nudged, home),
                       f"Шаг 3. {args.joint} на {args.delta:+.1f}° и обратно, {args.speed:.0f} °/с")

        far = tuple(v + 3 * args.delta if i == j else v for i, v in enumerate(home))
        print(f"\nШаг 4. Stop: переезд {args.joint} на {3 * args.delta:+.1f}°, stop через 1 с.")
        if await ask("  Выполнить?"):
            before = len(episodes)
            print(f"  submit -> {robot.submit('run', (far,))}")
            await asyncio.sleep(1.0)
            print(f"  stop -> {robot.submit('stop')}")
            await asyncio.sleep(0.5)
            held = joints_of(robot)
            await asyncio.sleep(1.0)
            drift = max(abs(a - b) for a, b in zip(joints_of(robot)[:5], held[:5]))
            last = episodes[-1] if len(episodes) > before else None
            print(f"  fsm={robot.snapshot()['state']['fsm']}  эпизод: {last}"
                  f"  дрейф за 1 с после stop: {drift:.2f}°")
            await run_plan(robot, episodes, (home,), "  Вернуться в исходную позу")

        if args.poses:
            plan = tuple(tuple(p) for p in json.loads(Path(args.poses).read_text()))
            await run_plan(robot, episodes, plan, f"Шаг 5. Позы из {args.poses}")
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\nCtrl-C: stop")
        robot.submit("stop")
    finally:
        if robot.snapshot() is not None:
            robot.submit("stop")
            await asyncio.to_thread(
                prompt, "\nОтключение снимет момент: рука обмякнет. Поддержите её и нажмите Enter ")
        await robot.close()
        await asyncio.wait([task], timeout=5)
        await hub.close()
        print("Отключено.")


def main(argv=None, cell_factory=None):
    p = argparse.ArgumentParser(description="Пошаговая проверка RobotAdapter на стенде")
    p.add_argument("--move", action="store_true", help="разрешить шаги с движением")
    p.add_argument("--joint", default="wrist_flex", choices=JOINTS[:5])
    p.add_argument("--delta", type=float, default=5.0, help="градусы для шагов 3-4")
    p.add_argument("--speed", type=float, default=min(10.0, SLOW_DEG_S), help="°/с")
    p.add_argument("--poses", help="JSON со списком поз в градусах")
    p.add_argument("--cell-config", help="cell.yaml (по умолчанию из so101_cell)")
    p.add_argument("--out", default="/tmp", help="куда сохранить кадры камер")
    args = p.parse_args(argv)
    if not 0 < abs(args.delta) <= 15:
        p.error("--delta должен быть в пределах 0..15°")
    asyncio.run(bench(args, cell_factory))


if __name__ == "__main__":
    main()
