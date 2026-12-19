from __future__ import annotations

from datetime import datetime
from time import monotonic

from roboweb.errors import HTTPError
from roboweb.orm import Database
from roboweb.response import JSONResponse, Response

from .contracts import ConflictError, EpisodeResult, Plan, Robot, Snapshot, UnavailableError
from .models import Episode, Pose, Scenario


class Store:
    def __init__(self, db: Database):
        self.db = db
        for model in (Pose, Scenario, Episode):
            model.create_table(db)

    def capture(self, name: str, snapshot: Snapshot | None) -> dict:
        if snapshot is None:
            raise UnavailableError("Нет данных от робота")
        sampled_at = snapshot.get("sampled_at")
        now = monotonic()
        if type(sampled_at) not in (int, float) or not now - 2 < sampled_at <= now:
            raise UnavailableError("Нет свежего снимка")

        state = snapshot.get("state")
        if not isinstance(state, dict):
            raise UnavailableError("Состояние робота недоступно")
        if state.get("fsm") != "IDLE" or state.get("safety") != "OK":
            raise ConflictError("Для записи позы нужен режим IDLE с разрешённым движением")

        joints = state.get("joints")
        if not isinstance(joints, list) or not all(isinstance(j, dict) for j in joints):
            raise ValueError("Некорректные данные суставов")
        angles = [joint.get("deg") for joint in joints]
        with self.db.transaction() as conn:
            return Pose.create(conn=conn, name=name, joints=angles).to_dict()

    def list_poses(self) -> list[dict]:
        with self.db.transaction() as conn:
            return [pose.to_dict() for pose in Pose.all(conn=conn)]

    def delete_pose(self, id: int) -> None:
        with self.db.transaction(immediate=True) as conn:
            pose = Pose.get(id, conn=conn)
            if any(id in scenario.pose_ids for scenario in Scenario.all(conn=conn)):
                raise ConflictError("Поза используется в сценарии")
            pose.delete(conn=conn)

    def create_scenario(self, name: str, pose_ids: list[int]) -> dict:
        scenario = Scenario(name=name, pose_ids=pose_ids)
        with self.db.transaction(immediate=True) as conn:
            for pose_id in set(scenario.pose_ids):
                Pose.get(pose_id, conn=conn)
            scenario.save(conn=conn)
        return scenario.to_dict()

    def list_scenarios(self) -> list[dict]:
        with self.db.transaction() as conn:
            return [scenario.to_dict() for scenario in Scenario.all(conn=conn)]

    def resolve(self, id: int) -> Plan:
        with self.db.transaction() as conn:
            scenario = Scenario.get(id, conn=conn)
            poses = {
                pose_id: tuple(map(float, Pose.get(pose_id, conn=conn).joints))
                for pose_id in set(scenario.pose_ids)
            }
        return tuple(poses[pose_id] for pose_id in scenario.pose_ids)

    def record(self, episode: EpisodeResult) -> None:
        with self.db.transaction() as conn:
            Episode.create(conn=conn, **episode)

    def list_episodes(self) -> list[dict]:
        with self.db.transaction() as conn:
            episodes = [event.to_dict() for event in Episode.all(conn=conn)]
        episodes.sort(key=lambda e: (datetime.fromisoformat(e["at"]), e["id"]), reverse=True)
        return episodes


def _body(request, *keys):
    data = request.json
    if not isinstance(data, dict) or data.keys() != set(keys):
        raise HTTPError(422, "Ожидаются поля: " + ", ".join(keys))
    return data


def _call(method, *args):
    try:
        return method(*args)
    except ConflictError as exc:
        raise HTTPError(409, str(exc)) from exc
    except UnavailableError as exc:
        raise HTTPError(503, "Нет свежих данных от робота") from exc
    except (LookupError, ValueError) as exc:
        if type(exc) is LookupError:
            raise HTTPError(404, "Запись не найдена") from exc
        if type(exc) is ValueError:
            raise HTTPError(422, "Некорректные данные позы или сценария") from exc
        raise


def register_storage(app, store: Store, robot: Robot):
    @app.get("/api/poses")
    def list_poses(request):
        return JSONResponse(_call(store.list_poses))

    @app.post("/api/poses")
    def capture(request):
        data = _body(request, "name")
        pose = _call(store.capture, data["name"], robot.snapshot())
        return JSONResponse(pose, status=201)

    @app.delete("/api/poses/{id:int}")
    def delete_pose(request, id: int):
        _call(store.delete_pose, id)
        return Response(status=204)

    @app.get("/api/scenarios")
    def list_scenarios(request):
        return JSONResponse(_call(store.list_scenarios))

    @app.post("/api/scenarios")
    def create_scenario(request):
        data = _body(request, "name", "pose_ids")
        scenario = _call(store.create_scenario, data["name"], data["pose_ids"])
        return JSONResponse(scenario, status=201)

    @app.get("/api/episodes")
    def list_episodes(request):
        return JSONResponse(_call(store.list_episodes))
