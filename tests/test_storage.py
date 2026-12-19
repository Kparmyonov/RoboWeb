from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic

import pytest

from examples.robot_cell.contracts import ConflictError, UnavailableError
from examples.robot_cell.storage_api import Store
from roboweb.orm import Database


@pytest.fixture
def store(tmp_path):
    return Store(Database(tmp_path / "cell.sqlite"))


def snapshot(*angles, fsm="IDLE", safety="OK"):
    return {
        "sampled_at": monotonic(),
        "state": {
            "fsm": fsm,
            "safety": safety,
            "joints": [{"deg": deg, "ma": None, "c": 31} for deg in angles],
        },
    }


def test_save_and_reopen(store):
    home = (0, 1, 2, 3, 4, 5)
    pick = (-10.5, 5, 12, 0, 0, 7)
    a = store.capture(" Home ", snapshot(*home))
    b = store.capture("Захват", snapshot(*pick))
    steps = [a["id"], b["id"], a["id"]]
    scenario = store.create_scenario(" Цикл ", steps)

    reopened = Store(Database(store.db.path))
    assert reopened.list_poses() == [a, b]
    assert reopened.list_scenarios() == [{"id": scenario["id"], "name": "Цикл", "pose_ids": steps}]
    plan = reopened.resolve(scenario["id"])
    assert plan == (home, pick, home)
    assert all(isinstance(angle, float) for pose in plan for angle in pose)
    with pytest.raises(ConflictError):
        reopened.delete_pose(a["id"])
    assert reopened.list_poses() == [a, b]


def test_freshness_boundary(store, monkeypatch):
    data = snapshot(*range(6))
    monkeypatch.setattr("examples.robot_cell.storage_api.monotonic", lambda: 10.0)
    for sampled_at in (8, 7.99, 11, float("nan"), None):
        data["sampled_at"] = sampled_at
        with pytest.raises(UnavailableError):
            store.capture("Home", data)
    assert store.list_poses() == []
    data["sampled_at"] = 8.001
    assert store.capture("Home", data)["joints"] == list(range(6))


@pytest.mark.parametrize(
    "fsm, safety", [("RUNNING", "OK"), ("PAUSED", "OK"), ("FAULT", "BLOCKED"), ("IDLE", "BLOCKED")]
)
def test_capture_requires_idle_and_safe(store, fsm, safety):
    with pytest.raises(ConflictError):
        store.capture("Home", snapshot(*range(6), fsm=fsm, safety=safety))
    assert store.list_poses() == []


@pytest.mark.parametrize("bad_angle", [True, None, "1", float("inf"), float("nan"), 10**400])
def test_bad_angles(store, bad_angle):
    with pytest.raises(ValueError):
        store.capture("Home", snapshot(0, 1, 2, 3, 4, bad_angle))
    assert store.list_poses() == []


def test_wrong_joint_count(store):
    for count in (0, 5, 7):
        with pytest.raises(ValueError):
            store.capture("Home", snapshot(*range(count)))


def test_missing_references(store):
    pose = store.capture("Home", snapshot(*range(6)))
    with pytest.raises(LookupError):
        store.create_scenario("Bad", [pose["id"], 1234])
    assert store.list_scenarios() == []
    store.delete_pose(pose["id"])
    with pytest.raises(LookupError):
        store.delete_pose(pose["id"])
    with pytest.raises(LookupError):
        store.resolve(1234)
    replacement = store.capture("New", snapshot(*range(6)))
    assert replacement["id"] != pose["id"]


@pytest.mark.parametrize("ids", [[], "1", None, [0], [-1], [1.0], [True], [2**63]])
def test_bad_scenario(store, ids):
    with pytest.raises(ValueError):
        store.create_scenario("Test", ids)
    assert store.list_scenarios() == []


def test_journal_order_and_validation(store):
    event = {"at": "2026-12-19T10:00:00Z", "success": True, "duration": 2.4, "safety_events": 0}
    latest = {**event, "at": "20261219T100000.500+00:00", "success": False, "safety_events": 2}
    store.record(latest)
    store.record(event)
    for field, value in [("duration", -1), ("success", 1), ("safety_events", -1), ("at", "12:00")]:
        with pytest.raises(ValueError):
            store.record({**event, field: value})
    assert store.list_episodes() == [
        {"id": 1, **latest, "at": "2026-12-19T10:00:00.500000Z"},
        {"id": 2, **event},
    ]


def test_create_scenario_and_delete_pose_concurrently(store):
    pose_id = store.capture("Home", snapshot(*range(6)))["id"]
    barrier = Barrier(2, timeout=5)

    def create():
        barrier.wait()
        try:
            return store.create_scenario("Cycle", [pose_id])
        except LookupError:
            return None

    def delete():
        barrier.wait()
        try:
            store.delete_pose(pose_id)
        except ConflictError:
            return False
        return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        created = pool.submit(create)
        deleted = pool.submit(delete)

    if deleted.result():
        assert created.result() is None
        assert store.list_scenarios() == []
        assert store.list_poses() == []
    else:
        assert store.resolve(created.result()["id"]) == (tuple(range(6)),)
