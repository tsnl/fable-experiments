"""Player vehicle: an arcade "bicycle" model.

Velocity is split into a forward part (engine, brakes, drag) and a lateral
part that tyre grip bleeds away each step — pull the handbrake and the grip
drops, so the back end slides out. Simple enough to read in one sitting,
lively enough to be fun to drive.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .city import EDGE, City

ACCEL = 9.0            # m/s^2 under full throttle
BRAKE = 20.0
REVERSE = 5.0
DRAG = 0.006           # quadratic air drag; sets top speed ~130 km/h
ROLL = 0.8             # rolling resistance
WHEELBASE = 2.7
MAX_STEER = 0.55       # rad of steering lock at standstill
GRIP = 9.0             # 1/s lateral velocity decay
GRIP_HANDBRAKE = 1.7


def clamp(v: float, lo: float, hi: float) -> float:
    return min(hi, max(lo, v))


@dataclass(slots=True)
class InputState:
    forward: bool = False
    back: bool = False
    left: bool = False
    right: bool = False
    handbrake: bool = False


class Vehicle:
    """One player-controlled car. AI traffic uses its own simpler model."""

    def __init__(self, player_id: int, x: float, z: float, heading: float) -> None:
        self.id = player_id
        self.spawn = (x, z, heading)
        self.x = x
        self.z = z
        self.heading = heading
        self.vx = 0.0
        self.vz = 0.0
        self.steer = 0.0
        self.input = InputState()
        self.incidents = 0     # pedestrians clipped, so far
        self.collided = False  # true for one step after a solid hit

    def reset(self) -> None:
        self.x, self.z, self.heading = self.spawn
        self.vx = self.vz = self.steer = 0.0

    def forward_speed(self) -> float:
        """Signed speed along the nose: positive forward, negative reversing."""
        return self.vx * math.cos(self.heading) + self.vz * math.sin(self.heading)

    def speed(self) -> float:
        return math.hypot(self.vx, self.vz)

    def step(self, dt: float, city: City) -> None:
        inp = self.input
        fx, fz = math.cos(self.heading), math.sin(self.heading)
        rx, rz = -fz, fx
        v_fwd = self.vx * fx + self.vz * fz
        v_lat = self.vx * rx + self.vz * rz

        if inp.forward:
            v_fwd += ACCEL * dt
        if inp.back:
            v_fwd -= (BRAKE if v_fwd > 0.3 else REVERSE) * dt
        if inp.handbrake:
            v_fwd -= math.copysign(min(abs(v_fwd), 7 * dt), v_fwd)
        v_fwd -= (DRAG * v_fwd * abs(v_fwd) + ROLL * math.copysign(1, v_fwd)) * dt
        if not inp.forward and not inp.back and abs(v_fwd) < 0.4:
            v_fwd = 0.0
        v_fwd = clamp(v_fwd, -12.0, 40.0)

        # Less steering lock at speed keeps the car stable.
        lock = MAX_STEER / (1 + abs(v_fwd) * 0.045)
        want = ((1 if inp.right else 0) - (1 if inp.left else 0)) * lock
        self.steer += (want - self.steer) * min(1.0, 8 * dt)
        self.heading += (v_fwd / WHEELBASE) * math.tan(self.steer) * dt

        grip = GRIP_HANDBRAKE if inp.handbrake else GRIP
        v_lat *= max(0.0, 1 - grip * dt)

        self.vx = fx * v_fwd + rx * v_lat
        self.vz = fz * v_fwd + rz * v_lat
        self.x += self.vx * dt
        self.z += self.vz * dt

        self.collided = False
        self._collide_world(city)

    # The car's footprint is two circles on its long axis.
    def body_circles(self) -> list[tuple[float, float, float]]:
        fx, fz = math.cos(self.heading), math.sin(self.heading)
        return [
            (self.x + fx * 1.3, self.z + fz * 1.3, 1.0),
            (self.x - fx * 1.3, self.z - fz * 1.3, 1.0),
        ]

    def push(self, nx: float, nz: float, depth: float) -> None:
        """Push the car out along a contact normal; cancel velocity into it."""
        self.x += nx * depth
        self.z += nz * depth
        vn = self.vx * nx + self.vz * nz
        if vn < 0:
            self.vx -= nx * vn * 1.4  # slight bounce
            self.vz -= nz * vn * 1.4
            if vn < -3:
                self.collided = True

    def _collide_world(self, city: City) -> None:
        for cx, cz, cr in self.body_circles():
            for b in city.buildings:
                px = clamp(cx, b.x - b.w / 2, b.x + b.w / 2)
                pz = clamp(cz, b.z - b.d / 2, b.z + b.d / 2)
                dx, dz = cx - px, cz - pz
                d2 = dx * dx + dz * dz
                if d2 >= cr * cr:
                    continue
                d = math.sqrt(d2) or 0.001
                self.push(dx / d, dz / d, cr - d)
            for ox, oz, orad in city.round_obstacles:
                dx, dz = cx - ox, cz - oz
                rr = cr + orad
                d2 = dx * dx + dz * dz
                if d2 >= rr * rr:
                    continue
                d = math.sqrt(d2) or 0.001
                self.push(dx / d, dz / d, rr - d)
        if abs(self.x) > EDGE:
            self.x = clamp(self.x, -EDGE, EDGE)
            self.vx = 0.0
        if abs(self.z) > EDGE:
            self.z = clamp(self.z, -EDGE, EDGE)
            self.vz = 0.0
