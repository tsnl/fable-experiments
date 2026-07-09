"""AI traffic.

Each car follows lanes at a cruise speed, keeps a gap to whatever is ahead
(cars, players, pedestrians), obeys the traffic lights, and picks a random
turn at every intersection, sweeping through it along a quadratic bezier.

The controller is a single rule: everything the car must not hit becomes a
"free distance" — how far it may still travel — and the car's target speed
is whatever lets it stop within that distance.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .city import City, DIRS, Lane, ROAD_W, axis_of, opposite

if TYPE_CHECKING:
    from .pedestrians import Pedestrians
    from .vehicle import Vehicle

CRUISE_MIN, CRUISE_MAX = 8.0, 11.0
ACCEL = 3.5
BRAKE = 9.0            # emergency braking; comfort braking is COMFORT below
COMFORT = 6.0
CAR_GAP = 6.0          # stop this far (centre to centre) behind another car
PED_GAP = 4.0
STOP_MARGIN = 4.5      # stop line distance before the lane's end
SCAN = 65.0            # how far ahead a car looks
TURN_SPEEDS = {"straight": 7.0, "right": 3.5, "left": 4.5}


@dataclass(slots=True)
class Turn:
    """A bezier sweep through an intersection, from one lane to the next."""

    next_lane: Lane
    p0: tuple[float, float]
    p1: tuple[float, float]
    p2: tuple[float, float]
    length: float
    speed: float
    s: float = 0.0

    def point_at(self, t: float) -> tuple[float, float]:
        u = 1 - t
        return (
            u * u * self.p0[0] + 2 * u * t * self.p1[0] + t * t * self.p2[0],
            u * u * self.p0[1] + 2 * u * t * self.p1[1] + t * t * self.p2[1],
        )

    def tangent_at(self, t: float) -> tuple[float, float]:
        dx = 2 * (1 - t) * (self.p1[0] - self.p0[0]) + 2 * t * (self.p2[0] - self.p1[0])
        dz = 2 * (1 - t) * (self.p1[1] - self.p0[1]) + 2 * t * (self.p2[1] - self.p1[1])
        n = math.hypot(dx, dz) or 1.0
        return dx / n, dz / n


@dataclass(slots=True)
class TrafficCar:
    lane: Lane
    s: float               # distance travelled along the lane
    cruise: float
    color: int
    speed: float = 0.0
    turn: Turn | None = None
    stuck: float = 0.0     # seconds spent stationary, for deadlock breaking
    x: float = 0.0
    z: float = 0.0
    fx: float = 1.0        # facing (unit vector)
    fz: float = 0.0

    def heading(self) -> float:
        return math.atan2(self.fz, self.fx)


_CAR_COLORS = (0x4A6FA5, 0x8A8F98, 0xB8B4AA, 0x39423E, 0x7C4A43,
               0xC7B26A, 0x5E7364, 0x2F3A4A, 0x99A3AD, 0x6B4A64)


class Traffic:
    def __init__(self, city: City, count: int, rng: random.Random) -> None:
        self.city = city
        self.rng = rng
        self.cars: list[TrafficCar] = []
        for _ in range(count):
            self.spawn_car()

    def spawn_car(self) -> TrafficCar:
        """Add one car on a free stretch of lane. Public: scenarios use this."""
        # Rejection-sample a lane position that keeps a gap to existing cars.
        for _ in range(50):
            lane = self.rng.choice(self.city.lanes)
            s = self.rng.uniform(2, lane.length - 2)
            if all(c.lane is not lane or abs(c.s - s) > 10 for c in self.cars
                   if c.turn is None):
                break
        car = TrafficCar(
            lane=lane, s=s,
            cruise=self.rng.uniform(CRUISE_MIN, CRUISE_MAX),
            color=self.rng.choice(_CAR_COLORS),
        )
        self._place(car)
        self.cars.append(car)
        return car

    def _place(self, car: TrafficCar) -> None:
        """Refresh the car's world position and facing from its lane state."""
        if car.turn is not None:
            t = car.turn.s / car.turn.length
            car.x, car.z = car.turn.point_at(t)
            car.fx, car.fz = car.turn.tangent_at(t)
        else:
            dx, dz = DIRS[car.lane.dir]
            car.x = car.lane.sx + dx * car.s
            car.z = car.lane.sz + dz * car.s
            car.fx, car.fz = float(dx), float(dz)

    # Two circles per car, for player collision and mutual gap-keeping.
    def circles_of(self, car: TrafficCar) -> list[tuple[float, float, float]]:
        return [
            (car.x + car.fx * 1.3, car.z + car.fz * 1.3, 1.05),
            (car.x - car.fx * 1.3, car.z - car.fz * 1.3, 1.05),
        ]

    def step(self, dt: float, time: float, players: list["Vehicle"],
             pedestrians: "Pedestrians") -> None:
        for car in self.cars:
            self._step_car(car, dt, time, players, pedestrians)

    def _step_car(self, car: TrafficCar, dt: float, time: float,
                  players: list["Vehicle"], pedestrians: "Pedestrians") -> None:
        free = self._free_distance(car, players, pedestrians)

        # Cars mid-intersection ignore all but the nearest obstacles: a jam
        # inside the box must dissolve, not lock up.
        if car.turn is not None and car.stuck > 6:
            free = SCAN

        target = min(car.cruise, car.turn.speed if car.turn else car.cruise)
        if car.turn is None:
            stop_at = self._stop_distance(car, time)
            if stop_at is not None:
                free = min(free, stop_at)
        target = min(target, math.sqrt(2 * COMFORT * max(0.0, free)))
        if free < 0.3:
            target = 0.0

        car.speed += max(-BRAKE * dt, min(ACCEL * dt, target - car.speed))
        car.speed = max(0.0, car.speed)
        car.stuck = car.stuck + dt if car.speed < 0.3 else 0.0

        # Advance along the lane or through the intersection.
        if car.turn is not None:
            car.turn.s += car.speed * dt
            if car.turn.s >= car.turn.length:
                leftover = car.turn.s - car.turn.length
                car.lane = car.turn.next_lane
                car.s = leftover
                car.turn = None
        else:
            car.s += car.speed * dt
            if car.s >= car.lane.length:
                car.turn = self._choose_turn(car.lane)
                car.turn.s = car.s - car.lane.length
        self._place(car)

    def _free_distance(self, car: TrafficCar, players: list["Vehicle"],
                       pedestrians: "Pedestrians") -> float:
        """Distance the car may still travel before reaching an obstacle."""
        rxx, rzz = -car.fz, car.fx  # right of travel
        limit = 7.0 if car.turn is not None else SCAN
        free = SCAN

        def consider(ox: float, oz: float, lat_max: float, gap: float) -> None:
            nonlocal free
            dx, dz = ox - car.x, oz - car.z
            ahead = dx * car.fx + dz * car.fz
            lat = dx * rxx + dz * rzz
            if 0 < ahead < limit and abs(lat) < lat_max:
                free = min(free, ahead - gap)

        for other in self.cars:
            if other is not car:
                consider(other.x, other.z, 2.4, CAR_GAP)
        for p in players:
            consider(p.x, p.z, 2.4, CAR_GAP)
        for ped in pedestrians.peds:
            if ped.mode != "down":
                consider(ped.x, ped.z, 2.0, PED_GAP)
        return free

    def _stop_distance(self, car: TrafficCar, time: float) -> float | None:
        """Distance to the stop line, if the light says to stop."""
        lane = car.lane
        dist_end = lane.length - car.s
        light = City.light_for(lane.dst, axis_of(lane.dir), time)
        must_stop = light == "red" or (
            light == "amber" and dist_end > car.speed * 1.2 + 2
        )
        if not must_stop:
            return None
        stop_at = dist_end - STOP_MARGIN
        if stop_at < -0.5:
            return None  # already past the line when it changed: commit
        return stop_at

    def _choose_turn(self, lane: Lane) -> Turn:
        node = lane.dst
        options: list[tuple[Lane, str, float]] = []
        for d in range(4):
            nxt = node.out[d]
            if nxt is None or d == opposite(lane.dir):
                continue
            kind = ("straight" if d == lane.dir
                    else "right" if d == (lane.dir + 1) % 4 else "left")
            weight = {"straight": 2.2, "right": 1.4, "left": 1.0}[kind]
            options.append((nxt, kind, weight))
        total = sum(w for _, _, w in options)
        roll = self.rng.uniform(0, total)
        for nxt, kind, weight in options:
            roll -= weight
            if roll <= 0:
                break

        p0 = (lane.ex, lane.ez)
        p2 = (nxt.sx, nxt.sz)
        if kind == "straight":
            p1 = ((p0[0] + p2[0]) / 2, (p0[1] + p2[1]) / 2)
        elif DIRS[lane.dir][0] != 0:  # arriving along x, leaving along z
            p1 = (p2[0], p0[1])
        else:
            p1 = (p0[0], p2[1])
        turn = Turn(next_lane=nxt, p0=p0, p1=p1, p2=p2,
                    length=1.0, speed=TURN_SPEEDS[kind])
        # Measure the bezier once; 8 segments is plenty at intersection scale.
        length, prev = 0.0, p0
        for i in range(1, 9):
            pt = turn.point_at(i / 8)
            length += math.hypot(pt[0] - prev[0], pt[1] - prev[1])
            prev = pt
        turn.length = max(length, ROAD_W / 2)
        return turn
