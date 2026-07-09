"""The network layer: FastAPI app with one WebSocket endpoint.

The server is authoritative. Clients send input state; the simulation loop
ticks the world at a fixed rate and broadcasts snapshots to every connected
client. The browser client is served from client/dist when it has been built.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from .config import SimConfig
from .protocol import InputMsg, ResetMsg, client_msg_adapter
from .scenario import NullScenario, Scenario
from .sim.world import World

log = logging.getLogger("driving_sim")

CLIENT_DIST = Path(__file__).resolve().parents[2] / "client" / "dist"


class Server:
    """World + connected clients + the loop that ties them together."""

    def __init__(self, config: SimConfig, scenario: Scenario | None = None) -> None:
        self.config = config
        self.world = World(config)
        self.scenario = scenario or NullScenario()
        self.clients: dict[int, WebSocket] = {}  # player id -> socket

    async def run(self) -> None:
        """Tick the world forever, pacing against the wall clock."""
        self.scenario.on_start(self.world)
        tick_dt = 1 / self.config.tick_rate
        ticks_per_snapshot = max(1, self.config.tick_rate // self.config.snapshot_rate)
        next_tick = time.perf_counter()
        tick = 0
        while True:
            self.world.step(tick_dt)
            self.scenario.on_tick(self.world, tick_dt)
            tick += 1
            if tick % ticks_per_snapshot == 0:
                await self._broadcast(json.dumps(self.world.snapshot()))
            next_tick += tick_dt
            await asyncio.sleep(max(0.0, next_tick - time.perf_counter()))

    async def _broadcast(self, payload: str) -> None:
        for pid, ws in list(self.clients.items()):
            try:
                await ws.send_text(payload)
            except Exception:
                # The disconnect handler owns cleanup; just stop sending.
                self.clients.pop(pid, None)

    async def handle_client(self, ws: WebSocket) -> None:
        await ws.accept()
        player = self.world.add_player()
        self.clients[player.id] = ws
        log.info("player %d connected (%d online)", player.id, len(self.clients))
        try:
            await ws.send_text(json.dumps(self.world.welcome(player)))
            while True:
                raw = await ws.receive_text()
                try:
                    msg = client_msg_adapter.validate_json(raw)
                except ValidationError:
                    log.warning("player %d sent an invalid message", player.id)
                    continue
                if isinstance(msg, InputMsg):
                    inp = player.input
                    inp.forward = msg.forward
                    inp.back = msg.back
                    inp.left = msg.left
                    inp.right = msg.right
                    inp.handbrake = msg.handbrake
                elif isinstance(msg, ResetMsg):
                    player.reset()
        except WebSocketDisconnect:
            pass
        finally:
            self.clients.pop(player.id, None)
            self.world.remove_player(player.id)
            log.info("player %d disconnected (%d online)", player.id, len(self.clients))


def create_app(config: SimConfig | None = None,
               scenario: Scenario | None = None) -> FastAPI:
    server = Server(config or SimConfig(), scenario)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        loop_task = asyncio.create_task(server.run())
        yield
        loop_task.cancel()

    app = FastAPI(title="driving-sim", lifespan=lifespan)
    app.state.server = server

    @app.get("/healthz")
    async def healthz() -> JSONResponse:
        return JSONResponse({
            "ok": True,
            "players": len(server.clients),
            "simTime": round(server.world.time, 1),
        })

    @app.websocket("/ws")
    async def ws_endpoint(ws: WebSocket) -> None:
        await server.handle_client(ws)

    if CLIENT_DIST.is_dir():
        app.mount("/", StaticFiles(directory=CLIENT_DIST, html=True), name="client")
    else:
        @app.get("/")
        async def no_client() -> JSONResponse:
            return JSONResponse(
                {"error": "client not built — run `npm install && npm run build` "
                          "in the client/ directory, then restart"},
                status_code=503,
            )

    return app
