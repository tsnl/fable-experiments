"""The world: one city, its traffic and pedestrians, and the connected
players' cars. `step()` advances everything by a fixed timestep; `snapshot()`
returns the compact dict that is broadcast to clients.

This module is deliberately free of any networking or asyncio so it can be
driven headless (see __main__.py --headless) or from tests and scenarios.
"""

from __future__ import annotations

import math
import random
from itertools import combinations

from ..config import SimConfig
from .city import City, LANE_OFF
from .pedestrians import Pedestrians
from .traffic import Traffic
from .vehicle import Vehicle


class World:
    def __init__(self, config: SimConfig) -> None:
        self.config = config
        self.time = 0.0
        self.city = City(config.seed)
        rng = random.Random(config.seed + 1)
        self.traffic = Traffic(self.city, config.n_traffic, rng)
        self.pedestrians = Pedestrians(self.city, config.n_pedestrians, rng)
        self.players: dict[int, Vehicle] = {}
        self._next_player_id = 1
        self._spawn_rng = random.Random(config.seed + 2)

    # ------------------------------------------------------------- players

    def add_player(self) -> Vehicle:
        pid = self._next_player_id
        self._next_player_id += 1
        x, z, heading = self._find_spawn()
        player = Vehicle(pid, x, z, heading)
        self.players[pid] = player
        return player

    def remove_player(self, pid: int) -> None:
        self.players.pop(pid, None)

    def _find_spawn(self) -> tuple[float, float, float]:
        """A lane midpoint with no car nearby, facing along the lane."""
        for attempt in range(80):
            lane = self._spawn_rng.choice(self.city.lanes)
            x = (lane.sx + lane.ex) / 2
            z = (lane.sz + lane.ez) / 2
            # Face new drivers into town, not out over the city limits.
            inward = (lane.ex - lane.sx) * -x + (lane.ez - lane.sz) * -z
            if inward < 0 and attempt < 60:
                continue
            heading = math.atan2(lane.ez - lane.sz, lane.ex - lane.sx)
            clear = all(math.hypot(c.x - x, c.z - z) > 12 for c in self.traffic.cars)
            clear = clear and all(
                math.hypot(p.x - x, p.z - z) > 12 for p in self.players.values()
            )
            if clear or attempt == 79:
                # A packed city is not an error; worst case, spawn mid-lane anyway.
                return x, z, heading
        raise AssertionError("unreachable")

    # ------------------------------------------------------------ stepping

    def step(self, dt: float) -> None:
        self.time += dt
        players = list(self.players.values())
        for player in players:
            player.step(dt, self.city)
        self._collide_player_pairs(players)
        for player in players:
            self._collide_player_traffic(player)
        self.traffic.step(dt, self.time, players, self.pedestrians)
        self.pedestrians.step(dt, self.time, players)

    def _collide_player_traffic(self, player: Vehicle) -> None:
        """The player yields; traffic keeps its lane."""
        for car in self.traffic.cars:
            for ox, oz, orad in self.traffic.circles_of(car):
                for cx, cz, cr in player.body_circles():
                    dx, dz = cx - ox, cz - oz
                    rr = cr + orad
                    d2 = dx * dx + dz * dz
                    if d2 >= rr * rr:
                        continue
                    d = math.sqrt(d2) or 0.001
                    player.push(dx / d, dz / d, rr - d)
                    player.collided = True

    def _collide_player_pairs(self, players: list[Vehicle]) -> None:
        for a, b in combinations(players, 2):
            for ax, az, ar in a.body_circles():
                for bx, bz, br in b.body_circles():
                    dx, dz = ax - bx, az - bz
                    rr = ar + br
                    d2 = dx * dx + dz * dz
                    if d2 >= rr * rr:
                        continue
                    d = math.sqrt(d2) or 0.001
                    half = (rr - d) / 2
                    a.push(dx / d, dz / d, half)
                    b.push(-dx / d, -dz / d, half)

    # ------------------------------------------------------------ snapshot

    def snapshot(self) -> dict:
        return {
            "type": "snapshot",
            "t": round(self.time, 3),
            "players": [
                {
                    "id": p.id,
                    "x": round(p.x, 2), "z": round(p.z, 2),
                    "heading": round(p.heading, 3),
                    "vx": round(p.vx, 2), "vz": round(p.vz, 2),
                    "steer": round(p.steer, 3),
                    "incidents": p.incidents,
                    "hit": p.collided,
                }
                for p in self.players.values()
            ],
            # Traffic and pedestrians are fixed-size pools, so plain arrays
            # keep the payload small: [x, z, heading] and [x, z, heading, down].
            "traffic": [
                [round(c.x, 2), round(c.z, 2), round(c.heading(), 3)]
                for c in self.traffic.cars
            ],
            "peds": [
                [round(p.x, 2), round(p.z, 2), round(p.heading, 3),
                 1 if p.mode == "down" else 0]
                for p in self.pedestrians.peds
            ],
        }

    def welcome(self, player: Vehicle) -> dict:
        """The first message a client receives: who they are and the city."""
        return {
            "type": "welcome",
            "playerId": player.id,
            "tickRate": self.config.tick_rate,
            "snapshotRate": self.config.snapshot_rate,
            "trafficColors": [c.color for c in self.traffic.cars],
            "pedCount": len(self.pedestrians.peds),
            "city": self.city.to_client_dict(),
        }


# Re-exported so scenarios can place things lane-relative without importing
# from sim internals.
__all__ = ["World", "LANE_OFF"]
