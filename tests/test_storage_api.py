from dataclasses import dataclass
from functools import partial
from inspect import iscoroutinefunction
from time import monotonic
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from examples.robot_cell import storage_api
from examples.robot_cell.contracts import Robot, Snapshot
from roboweb.orm.database import Database


@dataclass
class Response:
    body: bytes = b""
    status: int = 200


@dataclass
class JSONResponse:
    data: object
    status: int = 200


class HTTPError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(storage_api, "Response", Response)
    monkeypatch.setattr(storage_api, "JSONResponse", JSONResponse)
    monkeypatch.setattr(storage_api, "HTTPError", HTTPError)
    routes = {}

    def route(method, path):
        def register(handler):
            assert not iscoroutinefunction(handler)
            routes[method, path] = handler
            return handler

        return register

    app = SimpleNamespace(
        get=partial(route, "GET"), post=partial(route, "POST"), delete=partial(route, "DELETE")
    )
    store = storage_api.Store(Database(tmp_path / "cell.sqlite"))
    robot = Mock(spec=Robot)
    robot.snapshot.return_value = Snapshot(
        sampled_at=monotonic(),
        state={"fsm": "IDLE", "safety": "OK", "joints": [{"deg": i} for i in range(6)]},
    )
    storage_api.register_storage(app, store, robot)

    def call(method, path, body=None, **params):
        return routes[method, path](SimpleNamespace(json=body), **params)

    return call, robot, store


def test_capture_and_delete(api):
    call, robot, _ = api
    pose = call("POST", "/api/poses", {"name": "  Дом  "})
    robot.snapshot.assert_called_once_with()
    assert pose.status == 201
    pose_id = pose.data["id"]
    assert pose_id > 0
    assert pose.data == {"id": pose_id, "name": "Дом", "joints": list(range(6))}
    assert call("GET", "/api/poses") == JSONResponse([pose.data])
    assert call("DELETE", "/api/poses/{id:int}", id=pose_id) == Response(status=204)
    assert call("GET", "/api/poses") == JSONResponse([])


def test_scenario_protects_pose(api):
    call, _, _ = api
    pose_id = call("POST", "/api/poses", {"name": "Home"}).data["id"]
    body = {"name": "Цикл", "pose_ids": [pose_id, pose_id]}
    created = call("POST", "/api/scenarios", body)
    scenario_id = created.data["id"]
    assert scenario_id > 0
    assert created == JSONResponse({"id": scenario_id, **body}, status=201)
    assert call("GET", "/api/scenarios") == JSONResponse([created.data])
    with pytest.raises(HTTPError) as error:
        call("DELETE", "/api/poses/{id:int}", id=pose_id)
    assert error.value.status == 409


def test_journal(api):
    call, _, store = api
    result = {"at": "2026-12-19T10:00:00Z", "success": False, "duration": 2.4, "safety_events": 1}
    store.record(result)
    response = call("GET", "/api/episodes")
    assert response.status == 200
    (episode,) = response.data
    assert episode["id"] > 0
    assert episode == {"id": episode["id"], **result}
    assert episode["success"] is False


@pytest.mark.parametrize(
    "path, body, status",
    [
        ("/api/poses", [], 422),
        ("/api/poses", {"name": "  "}, 422),
        ("/api/poses", {"name": "X" * 61}, 422),
        ("/api/poses", {"name": "Home", "joints": [0] * 6}, 422),
        ("/api/scenarios", {"name": "Cycle"}, 422),
        ("/api/scenarios", {"name": "Cycle", "pose_ids": [True]}, 422),
        ("/api/scenarios", {"name": "Cycle", "pose_ids": [42]}, 404),
    ],
)
def test_post_errors(api, path, body, status):
    call, _, _ = api
    with pytest.raises(HTTPError) as error:
        call("POST", path, body)
    assert error.value.status == status
    assert str(error.value).strip()


def test_missing_snapshot_and_unexpected_robot_error(api):
    call, robot, _ = api
    robot.snapshot.return_value = None
    with pytest.raises(HTTPError) as error:
        call("POST", "/api/poses", {"name": "Home"})
    assert error.value.status == 503

    robot.snapshot.side_effect = KeyError("sensor")
    with pytest.raises(KeyError, match="sensor"):
        call("POST", "/api/poses", {"name": "Home"})


def test_storage_errors_do_not_expose_internal_details(api, monkeypatch):
    call, _, store = api
    with pytest.raises(HTTPError) as error:
        call("DELETE", "/api/poses/{id:int}", id=12)
    assert error.value.status == 404

    monkeypatch.setattr(store, "list_poses", Mock(side_effect=ValueError("private")))
    with pytest.raises(HTTPError) as error:
        call("GET", "/api/poses")
    assert "private" not in str(error.value)

    monkeypatch.setattr(store, "list_poses", Mock(side_effect=KeyError("id")))
    with pytest.raises(KeyError):
        call("GET", "/api/poses")
