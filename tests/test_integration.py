import asyncio
import json

import pytest

from examples.robot_cell.app import build_app
from examples.robot_cell.cameras import CameraHub
from examples.robot_cell.events import EpisodeQueue, publish_episode
from examples.robot_cell.mock_robot import MockRobot
from examples.robot_cell.storage_api import Store
from roboweb.orm.database import Database
from roboweb.server import handle_client


@pytest.mark.asyncio
async def test_integration(tmp_path):
    queue = EpisodeQueue(maxsize=100)
    robot = MockRobot(lambda result: publish_episode(queue, result))
    store = Store(Database(str(tmp_path / "test.sqlite3")))
    app = build_app(robot, store, CameraHub(), queue)

    server = None

    async def request(method, path, data=None):
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", port
        )

        body = json.dumps(data).encode() if data is not None else b""

        headers = (
            f"{method} {path} HTTP/1.1\r\n"
            "Host: 127.0.0.1:8080\r\n"
            "Origin: http://127.0.0.1:8080\r\n"
            "X-RoboWeb: 1\r\n"
            "Content-Type: application/json\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        )

        try:
            writer.write(headers.encode() + body)
            await writer.drain()
            raw = await asyncio.wait_for(reader.read(), timeout=5)
        finally:
            writer.close()
            await writer.wait_closed()

        head, _, payload = raw.partition(b"\r\n\r\n")
        status = int(head.split()[1])

        return status, json.loads(payload) if payload else None

    try:
        for callback in app.startup_callbacks:
            await callback()

        server = await asyncio.start_server(
            lambda r, w: handle_client(r, w, app),
            "127.0.0.1",
            0,
        )
        port = server.sockets[0].getsockname()[1]

        await asyncio.sleep(0.1)

        status, state = await request("GET", "/api/state")
        assert status == 200
        assert state["fsm"] == "IDLE"
        assert len(state["joints"]) == 6

        status, pose = await request(
            "POST", "/api/poses", {"name": "Home"}
        )
        assert status == 201

        status, scenario = await request(
            "POST",
            "/api/scenarios",
            {"name": "Cycle", "pose_ids": [pose["id"]] * 2},
        )
        assert status == 201
        assert scenario["pose_ids"] == [pose["id"]] * 2

        status, _ = await request(
            "DELETE", f"/api/poses/{pose['id']}"
        )
        assert status == 409

        status, result = await request(
            "POST", f"/api/scenarios/{scenario['id']}/run", {}
        )
        assert status == 202
        assert result["accepted"] is True

        async with asyncio.timeout(5):
            while True:
                status, episodes = await request(
                    "GET", "/api/episodes"
                )
                assert status == 200

                if episodes:
                    break

                await asyncio.sleep(0.05)

        assert len(episodes) == 1
        assert episodes[0]["success"] is True
        assert episodes[0]["duration"] > 0
        assert episodes[0]["safety_events"] == 0

        status, state = await request("GET", "/api/state")
        assert status == 200
        assert state["fsm"] == "IDLE"

    finally:
        if server is not None:
            server.close()
            await server.wait_closed()

        try:
            for callback in reversed(app.shutdown_callbacks):
                await callback()
        finally:
            app.executor.shutdown(wait=True)
