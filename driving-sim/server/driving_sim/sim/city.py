"""The city: a square grid of blocks separated by two-lane roads.

This module owns the road network — intersections ("nodes"), directed lanes
between them, traffic-light timing — plus the placement of buildings, trees
and traffic-light poles. The network drives the simulation; the placement
data is shipped to clients once at connect time so they can build scenery.

Coordinates: x grows east, z grows south, y is up (matching the client's
three.js scene). All simulation happens in the x/z plane.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Literal

# Layout constants. The client receives these in the welcome message and
# reconstructs roads, sidewalks and crossings from them deterministically.
BLOCKS = 6                  # city is BLOCKS x BLOCKS blocks
ROAD_W = 8.0                # road width: two 4 m lanes
BLOCK = 36.0                # block side length
PITCH = BLOCK + ROAD_W      # distance between intersection centres
LANE_OFF = ROAD_W / 4       # lane centre offset from road centre
CURB_H = 0.12               # sidewalk height above the road
SIDEWALK = 3.0              # sidewalk width inside each block
EDGE = BLOCKS * PITCH / 2 + 50  # soft world boundary
ORIGIN = -BLOCKS * PITCH / 2    # first intersection; centres the city

# Directions are indices: 0 east (+x), 1 south (+z), 2 west (-x), 3 north (-z).
DIRS = ((1, 0), (0, 1), (-1, 0), (0, -1))


def opposite(d: int) -> int:
    return (d + 2) % 4


def axis_of(d: int) -> int:
    """A road's axis: 0 for east-west traffic, 1 for north-south traffic."""
    return 0 if d in (0, 2) else 1


Light = Literal["green", "amber", "red"]

# One fixed cycle at every intersection, shifted by the node's phase offset:
# 0-8 s east-west green, 8-10 s amber, 10-18 s north-south green, 18-20 amber.
CYCLE = 20.0
_WINDOWS = {0: (0.0, 8.0, 10.0), 1: (10.0, 18.0, 20.0)}


@dataclass(slots=True)
class Node:
    """An intersection."""

    index: int
    gx: int
    gz: int
    x: float
    z: float
    offset: float                       # traffic-light phase offset in seconds
    out: list["Lane | None"] = field(default_factory=lambda: [None, None, None, None])


@dataclass(slots=True)
class Lane:
    """A directed lane between two adjacent intersections.

    Runs from just outside the intersection at `src` to the stop line just
    before the intersection at `dst`, offset to the right-hand side of travel.
    """

    id: int
    src: Node
    dst: Node
    dir: int
    sx: float
    sz: float
    ex: float
    ez: float
    length: float


@dataclass(frozen=True, slots=True)
class Building:
    x: float
    z: float
    w: float
    d: float
    h: float
    color: int


@dataclass(frozen=True, slots=True)
class Tree:
    x: float
    z: float
    r: float  # crown radius
    h: float  # crown height
    color: int


@dataclass(frozen=True, slots=True)
class LightPole:
    """A traffic-light fixture for traffic arriving along direction (dx, dz)."""

    x: float
    z: float
    dx: int
    dz: int
    node_index: int
    axis: int


_WALL_COLORS = (0xB9A892, 0x8E99A5, 0xA98A7C, 0x9CB1A0, 0xC0B499, 0x8B8F96, 0xB4938F)
_LEAF_COLORS = (0x4D7A3A, 0x5D8A44, 0x3F6D33)


class City:
    """Deterministic city: same seed, same city, on server and in tests."""

    def __init__(self, seed: int = 42) -> None:
        rng = random.Random(seed)
        self.nodes: list[Node] = []
        self.lanes: list[Lane] = []
        self.buildings: list[Building] = []
        self.trees: list[Tree] = []
        self.poles: list[LightPole] = []
        # Solid obstacles for collision: building AABBs and small circles
        # (tree trunks, light poles).
        self.round_obstacles: list[tuple[float, float, float]] = []  # x, z, radius

        self._build_network(rng)
        self._build_blocks(rng)
        self._build_poles()

    # ------------------------------------------------------------- network

    def _build_network(self, rng: random.Random) -> None:
        for gz in range(BLOCKS + 1):
            for gx in range(BLOCKS + 1):
                self.nodes.append(Node(
                    index=len(self.nodes), gx=gx, gz=gz,
                    x=ORIGIN + gx * PITCH, z=ORIGIN + gz * PITCH,
                    offset=rng.uniform(0, CYCLE),
                ))
        for node in self.nodes:
            for d, (dx, dz) in enumerate(DIRS):
                dst = self.node_at(node.gx + dx, node.gz + dz)
                if dst is None:
                    continue
                rx, rz = -dz, dx  # unit vector pointing right of travel
                sx = node.x + dx * ROAD_W / 2 + rx * LANE_OFF
                sz = node.z + dz * ROAD_W / 2 + rz * LANE_OFF
                length = PITCH - ROAD_W
                lane = Lane(
                    id=len(self.lanes), src=node, dst=dst, dir=d,
                    sx=sx, sz=sz, ex=sx + dx * length, ez=sz + dz * length,
                    length=length,
                )
                node.out[d] = lane
                self.lanes.append(lane)

    def node_at(self, gx: int, gz: int) -> Node | None:
        if not (0 <= gx <= BLOCKS and 0 <= gz <= BLOCKS):
            return None
        return self.nodes[gz * (BLOCKS + 1) + gx]

    # ------------------------------------------------------ traffic lights

    @staticmethod
    def light_for(node: Node, axis: int, time: float) -> Light:
        t = (time + node.offset) % CYCLE
        g0, g1, a1 = _WINDOWS[axis]
        if g0 <= t < g1:
            return "green"
        if g1 <= t < a1:
            return "amber"
        return "red"

    @classmethod
    def ped_can_cross(cls, node: Node, road_axis: int, time: float) -> bool:
        """Pedestrians step off the curb only if the cars they would cross in
        front of are held at red now *and* for a few more seconds."""
        return (cls.light_for(node, road_axis, time) == "red"
                and cls.light_for(node, road_axis, time + 3) == "red")

    # ------------------------------------------------------------- terrain

    @staticmethod
    def ground_height(x: float, z: float) -> float:
        """Sidewalk slabs sit a curb height above the road."""
        lx, lz = x - ORIGIN, z - ORIGIN
        bx, bz = int(lx // PITCH), int(lz // PITCH)
        if not (0 <= bx < BLOCKS and 0 <= bz < BLOCKS):
            return 0.0
        px, pz = lx - bx * PITCH, lz - bz * PITCH
        in_x = ROAD_W / 2 < px < PITCH - ROAD_W / 2
        in_z = ROAD_W / 2 < pz < PITCH - ROAD_W / 2
        return CURB_H if in_x and in_z else 0.0

    @staticmethod
    def block_corners(bx: int, bz: int) -> list[tuple[float, float]]:
        """The corners of a block's sidewalk loop, indexed 0 NW, 1 NE, 2 SE,
        3 SW. Pedestrians walk between these."""
        x0 = ORIGIN + bx * PITCH + ROAD_W / 2 + SIDEWALK / 2
        z0 = ORIGIN + bz * PITCH + ROAD_W / 2 + SIDEWALK / 2
        x1 = x0 + BLOCK - SIDEWALK
        z1 = z0 + BLOCK - SIDEWALK
        return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]

    # ----------------------------------------------------------- placement

    def _build_blocks(self, rng: random.Random) -> None:
        for bx in range(BLOCKS):
            for bz in range(BLOCKS):
                cx = ORIGIN + bx * PITCH + PITCH / 2
                cz = ORIGIN + bz * PITCH + PITCH / 2
                park = rng.random() < 0.15
                if not park:
                    # Up to four buildings on a 2x2 grid of lots.
                    for ox, oz in ((-7.5, -7.5), (7.5, -7.5), (-7.5, 7.5), (7.5, 7.5)):
                        if rng.random() < 0.18:
                            continue  # leave the lot as lawn
                        w = 9 + rng.random() * 4
                        d = 9 + rng.random() * 4
                        h = 7 + rng.random() * rng.random() * 30
                        self.buildings.append(Building(
                            x=cx + ox, z=cz + oz, w=w, d=d, h=h,
                            color=rng.choice(_WALL_COLORS),
                        ))
                # Trees: a loose ring on the sidewalk, plus extras in parks.
                spots: list[tuple[float, float]] = []
                t = BLOCK / 2 - SIDEWALK / 2
                s = -t + 4
                while s <= t - 4:
                    spots += [(s, -t), (s, t), (-t, s), (t, s)]
                    s += 9
                inner = BLOCK - 2 * SIDEWALK
                if park:
                    spots += [((rng.random() - 0.5) * inner * 0.8,
                               (rng.random() - 0.5) * inner * 0.8) for _ in range(8)]
                for ox, oz in spots:
                    if not park and rng.random() < 0.55:
                        continue
                    self.trees.append(Tree(
                        x=cx + ox, z=cz + oz,
                        r=1.1 + rng.random() * 0.5, h=2.2 + rng.random() * 1.2,
                        color=rng.choice(_LEAF_COLORS),
                    ))

        for tree in self.trees:
            self.round_obstacles.append((tree.x, tree.z, 0.35))

    def _build_poles(self) -> None:
        for node in self.nodes:
            for d, (dx, dz) in enumerate(DIRS):
                # A light for traffic arriving *along* d exists iff that
                # approach exists.
                if self.node_at(node.gx - dx, node.gz - dz) is None:
                    continue
                rx, rz = -dz, dx
                x = node.x - dx * (ROAD_W / 2 + 0.7) + rx * (ROAD_W / 2 + 0.7)
                z = node.z - dz * (ROAD_W / 2 + 0.7) + rz * (ROAD_W / 2 + 0.7)
                self.poles.append(LightPole(
                    x=x, z=z, dx=dx, dz=dz, node_index=node.index, axis=axis_of(d),
                ))
                self.round_obstacles.append((x, z, 0.22))

    # ------------------------------------------------------------- export

    def to_client_dict(self) -> dict:
        """Everything a client needs to build scenery and tick light lamps."""
        return {
            "params": {
                "blocks": BLOCKS, "roadW": ROAD_W, "block": BLOCK, "pitch": PITCH,
                "laneOff": LANE_OFF, "curbH": CURB_H, "sidewalk": SIDEWALK,
                "cycle": CYCLE, "origin": ORIGIN, "edge": EDGE,
            },
            "nodeOffsets": [round(n.offset, 3) for n in self.nodes],
            "buildings": [
                [round(b.x, 2), round(b.z, 2), round(b.w, 2), round(b.d, 2),
                 round(b.h, 2), b.color] for b in self.buildings
            ],
            "trees": [
                [round(t.x, 2), round(t.z, 2), round(t.r, 2), round(t.h, 2), t.color]
                for t in self.trees
            ],
            "poles": [
                [round(p.x, 2), round(p.z, 2), p.dx, p.dz, p.node_index, p.axis]
                for p in self.poles
            ],
        }
