"""Pedestrians.

Each pedestrian walks the sidewalk loop of a block, corner to corner. At a
corner they sometimes cross to the neighbouring block — but only over a
zebra crossing, and only while the cars they'd cross in front of are held
at a red light. A player who clips one knocks them down; they get back up
somewhere else, and the player's incident count goes up.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from .city import BLOCKS, City

if TYPE_CHECKING:
    from .vehicle import Vehicle

# At corner `ci` of a block, one may cross east/west or north/south. Each
# entry: corner index -> (block delta, target corner, node offset, road axis).
# The node offset locates the intersection whose light governs the crossing,
# relative to the block's grid position.
_CROSSINGS: dict[int, list[tuple[tuple[int, int], int, tuple[int, int], int]]] = {
    0: [((-1, 0), 1, (0, 0), 1), ((0, -1), 3, (0, 0), 0)],   # NW: west, north
    1: [((1, 0), 0, (1, 0), 1), ((0, -1), 2, (1, 0), 0)],    # NE: east, north
    2: [((1, 0), 3, (1, 1), 1), ((0, 1), 1, (1, 1), 0)],     # SE: east, south
    3: [((-1, 0), 2, (0, 1), 1), ((0, 1), 0, (0, 1), 0)],    # SW: west, south
}

WALK_MIN, WALK_MAX = 1.1, 1.7
CROSS_CHANCE = 0.4
KNOCK_SPEED = 2.0     # players slower than this just nudge pedestrians
DOWN_SECONDS = 4.0

Mode = Literal["walk", "cross", "down"]


@dataclass(slots=True)
class Pedestrian:
    bx: int
    bz: int
    corner: int          # corner index currently walked *towards*
    clockwise: bool
    speed: float
    x: float
    z: float
    tx: float            # current target point
    tz: float
    mode: Mode = "walk"
    heading: float = 0.0
    vx: float = 0.0      # only used while knocked down (sliding)
    vz: float = 0.0
    down_timer: float = 0.0


class Pedestrians:
    def __init__(self, city: City, count: int, rng: random.Random) -> None:
        self.city = city
        self.rng = rng
        self.peds: list[Pedestrian] = []
        for _ in range(count):
            bx = rng.randrange(BLOCKS)
            bz = rng.randrange(BLOCKS)
            corner = rng.randrange(4)
            x, z = city.block_corners(bx, bz)[corner]
            ped = Pedestrian(
                bx=bx, bz=bz, corner=corner, clockwise=rng.random() < 0.5,
                speed=rng.uniform(WALK_MIN, WALK_MAX), x=x, z=z, tx=x, tz=z,
            )
            self._next_corner(ped)
            self.peds.append(ped)

    def _next_corner(self, ped: Pedestrian) -> None:
        step = 1 if ped.clockwise else -1
        ped.corner = (ped.corner + step) % 4
        ped.tx, ped.tz = self.city.block_corners(ped.bx, ped.bz)[ped.corner]

    def _try_cross(self, ped: Pedestrian, time: float) -> bool:
        options = _CROSSINGS[ped.corner][:]
        self.rng.shuffle(options)
        for (dbx, dbz), target_corner, (ngx, ngz), road_axis in options:
            nbx, nbz = ped.bx + dbx, ped.bz + dbz
            if not (0 <= nbx < BLOCKS and 0 <= nbz < BLOCKS):
                continue
            node = self.city.node_at(ped.bx + ngx, ped.bz + ngz)
            assert node is not None
            if not City.ped_can_cross(node, road_axis, time):
                continue
            ped.mode = "cross"
            ped.bx, ped.bz = nbx, nbz
            ped.corner = target_corner
            ped.tx, ped.tz = self.city.block_corners(nbx, nbz)[target_corner]
            return True
        return False

    def step(self, dt: float, time: float, players: list["Vehicle"]) -> None:
        for ped in self.peds:
            if ped.mode == "down":
                self._step_down(ped, dt, players)
                continue
            self._collide_players(ped, players)
            if ped.mode == "down":
                continue

            dx, dz = ped.tx - ped.x, ped.tz - ped.z
            dist = math.hypot(dx, dz)
            if dist < 0.4:
                ped.mode = "walk"
                if self.rng.random() < 0.1:
                    ped.clockwise = not ped.clockwise
                if not (self.rng.random() < CROSS_CHANCE and self._try_cross(ped, time)):
                    self._next_corner(ped)
                continue
            ped.heading = math.atan2(dz, dx)
            ped.x += (dx / dist) * ped.speed * dt
            ped.z += (dz / dist) * ped.speed * dt

    def _collide_players(self, ped: Pedestrian, players: list["Vehicle"]) -> None:
        for player in players:
            if math.hypot(player.x - ped.x, player.z - ped.z) > 1.5:
                continue
            if player.speed() < KNOCK_SPEED:
                continue
            ped.mode = "down"
            ped.down_timer = DOWN_SECONDS
            ped.vx = player.vx * 0.6
            ped.vz = player.vz * 0.6
            player.incidents += 1
            player.collided = True
            return

    def _step_down(self, ped: Pedestrian, dt: float, players: list["Vehicle"]) -> None:
        ped.x += ped.vx * dt
        ped.z += ped.vz * dt
        decay = max(0.0, 1 - 4 * dt)
        ped.vx *= decay
        ped.vz *= decay
        ped.down_timer -= dt
        if ped.down_timer > 0:
            return
        # Back on their feet — somewhere away from every player.
        for _ in range(30):
            bx = self.rng.randrange(BLOCKS)
            bz = self.rng.randrange(BLOCKS)
            corner = self.rng.randrange(4)
            x, z = self.city.block_corners(bx, bz)[corner]
            if all(math.hypot(p.x - x, p.z - z) > 30 for p in players):
                break
        ped.bx, ped.bz, ped.corner = bx, bz, corner
        ped.x, ped.z = x, z
        ped.mode = "walk"
        self._next_corner(ped)
